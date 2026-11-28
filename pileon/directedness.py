"""
Stage 2: who is each reply aimed at?

poster / mockery / critique / third_party / support / neutral

Uses a local zero-shot NLI model. Falls back to keyword rules if torch isn't
installed or use_nli=False (the tests use the fallback).
"""

import hashlib
import logging

from .config import DEFAULT_NLI_MODEL
from .text_rules import (CRITIQUE_CUE, HANDLE, SUPPORT_CUE, THIRD_PERSON, is_direct_profanity,
                         is_dunk, is_hostile, is_insult, is_person_profanity, is_positive,
                         is_quote_dunk, says_you)

log = logging.getLogger(__name__)

DIRECTIONS = ("poster", "mockery", "critique", "third_party", "support", "neutral")


class DirectednessClassifier:
    def __init__(self, use_nli: bool = True, model_name: str = DEFAULT_NLI_MODEL, batch_size: int = 16):
        self.model_name = model_name
        self.batch_size = batch_size
        self.pipe = None
        self.items_classified = 0
        self._cache = {}
        self._scores = {}
        if use_nli:
            self.pipe = self._load_pipeline(model_name)

    @property
    def backend(self) -> str:
        return f"nli:{self.model_name}" if self.pipe else "keyword-fallback"

    @staticmethod
    def _load_pipeline(model_name):
        try:
            import torch
            from transformers import pipeline
            if torch.backends.mps.is_available():
                device = "mps"
            elif torch.cuda.is_available():
                device = 0
            else:
                device = -1
            log.info("loading NLI model %s (first run downloads ~700MB)", model_name)
            return pipeline("zero-shot-classification", model=model_name, device=device)
        except Exception as exc:  # noqa: BLE001
            log.warning("NLI model unavailable (%s); using keyword fallback", str(exc)[:100])
            return None

    def classify(self, context: dict, texts, kinds) -> list:
        ctx_key = hashlib.sha1(repr(sorted(context.items())).encode()).hexdigest()
        keys = [(ctx_key, t, k) for t, k in zip(texts, kinds)]
        new = [i for i, key in enumerate(keys) if key not in self._cache]
        if new:
            new_texts = [texts[i] for i in new]
            if self.pipe:
                scores = self._nli_scores(context, new_texts)
            else:
                scores = [self._keyword_scores(t) for t in new_texts]
            for i, prob in zip(new, scores):
                self._cache[keys[i]] = self._pick_label(texts[i], kinds[i], prob, context)
                self._scores[keys[i]] = prob
            self.items_classified += len(new)
        return [self._cache[key] for key in keys]

    def is_confident_attack(self, context: dict, text: str, kind: str, label: str = None) -> bool:
        """Stricter check before labeling ONE reply (a public label on someone's post).

        The post-level share tolerates noise, but a mid attack score on its own also fires on
        heated or sarcastic disagreement ("are you fucking kidding me"), so a single reply
        needs a very high score or an insult / profanity / dunk pattern to back it up."""
        if label is None:
            label = self.classify(context, [text], [kind])[0]
        if label == "mockery":
            return True
        if label != "poster":
            return False
        ctx_key = hashlib.sha1(repr(sorted(context.items())).encode()).hexdigest()
        attack = self._scores.get((ctx_key, text, kind), {}).get("attack", 0.0)
        return (attack >= self.CONFIDENT_ATTACK or is_insult(text) or is_direct_profanity(text)
                or is_person_profanity(text))

    CONFIDENT_ATTACK = 0.85

    def _hypotheses(self, context):
        # name the poster so "he"/"this guy" about a quoted person isn't counted as an attack
        author = context.get("author", "")
        other = f'@{context["quoted_author"]} or anyone else' if context.get("quoted_author") else "someone else"
        return {
            "attack": f"insults or personally attacks @{author}, who wrote the original post",
            "critique": f"disagrees with or criticizes what @{author} posted",
            "other": f"insults or mocks {other}, not @{author}",
            "support": f"agrees with or supports @{author}",
        }

    def _premise(self, context):
        author = context.get("author", "")
        prefix = f'Original post by @{author}: "{context.get("text", "")[:300]}"'
        if context.get("quoted_text") or context.get("quoted_author"):
            prefix += (f'\n@{author} is quoting a post by @{context.get("quoted_author") or "someone else"}: '
                       f'"{context.get("quoted_text", "")[:250]}"')
        if context.get("alt"):
            prefix += f'\nImage description: "{context["alt"][:200]}"'
        return prefix

    def _nli_scores(self, context, texts):
        hypotheses = self._hypotheses(context)
        prefix = self._premise(context)
        inputs = [f'{prefix}\nResponse: "{t[:300]}"' for t in texts]
        outputs = self.pipe(inputs, candidate_labels=list(hypotheses.values()), multi_label=True,
                            hypothesis_template="The response {}.", batch_size=self.batch_size)
        outputs = outputs if isinstance(outputs, list) else [outputs]
        name_of = {v: k for k, v in hypotheses.items()}
        return [{name_of[label]: score for label, score in zip(o["labels"], o["scores"])}
                for o in outputs]

    @staticmethod
    def _keyword_scores(text):
        return {
            "attack": 0.0, "other": 0.0,
            "critique": 0.6 if CRITIQUE_CUE.search(text) else 0.0,
            "support": 0.6 if (SUPPORT_CUE.search(text) or is_positive(text)) else 0.0,
        }

    @staticmethod
    def _pick_label(text, kind, prob, context):
        attack, critique, other, support = (prob.get(k, 0.0) for k in ("attack", "critique", "other", "support"))
        you = says_you(text)
        third_person = bool(THIRD_PERSON.search(text))
        negative = is_insult(text)
        author = (context.get("author") or "").lower()
        names_other = any(m.lower().lstrip("@") != author for m in HANDLE.findall(text))

        about_someone_else = (third_person or names_other) and not you
        hostile = is_hostile(text) or is_person_profanity(text)

        # post shares someone else's content and the reply talks about a person, not to the poster
        if context.get("has_embed") and about_someone_else \
                and (negative or attack >= 0.5) and attack < 0.85:
            return "third_party"
        # "shut the fuck up", "dumbshit": the model often calls these 'critique'
        if hostile and not about_someone_else:
            return "poster"
        if attack >= 0.5 and attack >= other:
            return "poster"
        # in a reply "you" means the poster; in a quote it's often generic
        if kind == "reply" and you and (negative or attack >= 0.3):
            return "poster"
        # quote-dunk: holding the post up for ridicule ("bad take of the day", "🤡")
        if kind == "quote" and not about_someone_else and is_quote_dunk(text):
            return "mockery"
        if other >= 0.5 or (negative and names_other):
            return "third_party"
        if negative and third_person and context.get("has_embed"):
            return "third_party"
        if critique >= 0.5 or (kind == "reply" and you and critique >= 0.3):
            return "critique"
        if support >= 0.5:
            return "support"
        if is_dunk(text):
            return "mockery"
        return "neutral"
