"""
Pile-on harassment labeler for Bluesky (CS 5342 A3, Group 11).

    labeler = PolicyProposalLabeler(client, "labeler-inputs/pile-on")
    labeler.moderate_post(url)  ->  List[str]

Labels:
  potential-pile-on  the post is being swarmed by strangers attacking the poster
  pile-on-reply      a stranger's reply/quote attacking the poster of a pile-on

Borderline cases go to labeler.review_queue instead of getting a label.

Steps: precheck -> behaviour signals -> who replies are aimed at -> repeat check -> decide()
"""

import csv
import logging
import os
from pathlib import Path
from typing import List

from pileon import config
from pileon.bsky_api import BlueskyGateway, CacheMiss
from pileon.config import ABUSIVE_DIRECTIONS, Category, Thresholds
from pileon.directedness import DirectednessClassifier
from pileon.policy import (Decision, PostEvidence, RepeatEvidence, assess_directedness, assess_repeat,
                           decide)
from pileon.signals import compute_behavior_signals, is_context_limited, public_figure_reason

log = logging.getLogger(__name__)


class PolicyProposalLabeler:
    def __init__(self, client, input_dir: str, *, cache_mode: str = "auto", cache_dir: str = None,
                 use_nli: bool = True, nli_model: str = config.DEFAULT_NLI_MODEL,
                 stage2: str = "nli", llm_model: str = None,
                 thresholds: Thresholds = config.DEFAULT_THRESHOLDS,
                 repeat_posts: int = config.REPEAT_POSTS, gateway=None, classifier=None):
        self.input_dir = Path(input_dir)
        self.thresholds = thresholds
        self.repeat_posts = repeat_posts
        cache_dir = cache_dir or os.getenv("PILEON_CACHE_DIR", "fixtures")
        self.gateway = gateway or BlueskyGateway(client, cache_dir, cache_mode)
        if classifier is None and stage2 == "llm":
            from pileon.llm_directedness import DEFAULT_LLM_MODEL, LLMDirectednessClassifier
            classifier = LLMDirectednessClassifier(model=llm_model or DEFAULT_LLM_MODEL, cache_dir=cache_dir)
        self.classifier = classifier or DirectednessClassifier(use_nli=use_nli, model_name=nli_model)
        self.public_figures = self._load_public_figures()
        self.review_queue = {}   # url -> entry, local only
        self._evidence = {}      # uri -> PostEvidence

    def _load_public_figures(self) -> frozenset:
        path = self.input_dir / "public-figures.csv"
        if not path.exists():
            return frozenset()
        with open(path, newline="", encoding="utf-8") as fh:
            rows = [r for r in csv.reader(fh) if r and r[0].strip() and not r[0].startswith("#")]
        return frozenset(r[0].strip().lower().lstrip("@") for r in rows if r[0].strip().lower() != "handle")

    def moderate_post(self, url: str) -> List[str]:
        return self.explain(url)["labels"]

    def explain(self, url: str) -> dict:
        uri = self.gateway.url_to_uri(url)
        post = self.gateway.get_post(uri)
        result = {"url": url, "labels": [], "as_target": None, "as_participant": None}
        if post is None:
            result["as_target"] = Decision(Category.UNAVAILABLE, [], ["post unavailable"]).to_dict()
            return result

        # is this post the target of a pile-on?
        decision = self.decide_target(uri)
        result["as_target"] = decision.to_dict()
        labels = list(decision.labels)
        if decision.needs_review:
            self.review_queue[url] = {"url": url, "category": decision.category, "reasons": decision.reasons}

        # is it a reply/quote taking part in one?
        parent_uri = post["reply_parent_uri"] or post["quoted_uri"]
        if parent_uri:
            participant = self.decide_participant(post, parent_uri)
            result["as_participant"] = participant
            labels += participant["labels"]

        result["labels"] = sorted(set(labels))
        return result

    def decide_target(self, uri: str) -> Decision:
        # only fetch the expensive stuff when decide() asks for it
        evidence = self._stage1(uri)
        decision = decide(evidence, self.thresholds)
        if decision.needs_directedness:
            bundle = self.gateway.get_bundle(uri)
            evidence.directedness = assess_directedness(bundle, evidence.behavior, self.classifier)
            decision = decide(evidence, self.thresholds)
        if decision.needs_repeat:
            evidence.repeat = self._repeat_evidence(evidence)
            decision = decide(evidence, self.thresholds)
        return decision

    def _stage1(self, uri: str) -> PostEvidence:
        if uri in self._evidence:
            return self._evidence[uri]
        post = self.gateway.get_post(uri)
        evidence = PostEvidence(post=post)
        api_total = (post or {}).get("reply_count", 0) + (post or {}).get("quote_count", 0)
        if post is not None and api_total >= self.thresholds.min_interactions:
            bundle = self.gateway.get_bundle(uri)
            evidence.behavior = compute_behavior_signals(bundle)
            evidence.public_figure = public_figure_reason(
                bundle["profiles"].get(post["author_did"]), self.public_figures)
            evidence.context_limited = is_context_limited(post["context"])
        self._evidence[uri] = evidence
        return evidence

    def _repeat_evidence(self, evidence: PostEvidence) -> RepeatEvidence:
        attackers = evidence.directedness.abusive_dids
        if self.repeat_posts <= 0 or len(attackers) < self.thresholds.repeat_min_attackers:
            return RepeatEvidence(checked_posts=0)
        try:
            history = self.gateway.get_history(evidence.post["author_did"], self.repeat_posts,
                                               evidence.post["uri"])
        except CacheMiss:
            # not recorded in replay mode, decide without it
            log.warning("repeat check not in fixtures for %s; skipped", evidence.post["url"])
            return RepeatEvidence(checked_posts=0)
        return assess_repeat(history, attackers, self.classifier)

    def decide_participant(self, post: dict, parent_uri: str) -> dict:
        """Label a reply only if the parent is a labeled pile-on and the reply attacks the poster."""
        out = {"parent_uri": parent_uri, "parent_category": None, "direction": None,
               "labels": [], "reasons": []}
        parent_cat = self.decide_target(parent_uri).category
        out["parent_category"] = parent_cat
        if parent_cat not in config.LABELED_CATEGORIES:
            out["reasons"].append(f"parent post is '{parent_cat}', not a labeled pile-on")
            return out
        parent = self._evidence[parent_uri].post
        if post["author_did"] == parent["author_did"]:
            out["reasons"].append("reply is by the target themself")
            return out
        rel = self.gateway.get_relationships(parent["author_did"], [post["author_did"]]).get(post["author_did"], {})
        if rel.get("follows_target") or rel.get("followed_by_target"):
            out["reasons"].append("author has a follow relation with the target (in-network conflict, "
                                  "out of scope for this labeler)")
            return out
        direction = self._get_direction(post, parent_uri)
        out["direction"] = direction
        kind = "reply" if post["reply_parent_uri"] == parent_uri else "quote"
        context = self._evidence[parent_uri].post["context"]
        # the LLM backend may show a non-clear attack as 'critique' for the post-level share,
        # so it judges the reply from its own raw label whatever `direction` says
        ask = direction in ABUSIVE_DIRECTIONS or getattr(self.classifier, "judges_raw_label", False)
        confident = ask and self.classifier.is_confident_attack(context, post["text"], kind, direction)
        if confident:
            out["labels"] = [config.LABEL_REPLY]
            out["reasons"].append(f"stranger reply classified as an attack ('{direction}') inside a {parent_cat}")
        elif direction in ABUSIVE_DIRECTIONS:
            out["reasons"].append(f"reply classified '{direction}' but the attack signal is weak "
                                  f"(not a clear attack per {self.classifier.backend}): "
                                  f"not labeled one reply on that alone")
        else:
            out["reasons"].append(f"reply classified '{direction}': criticism, support and "
                                  f"third-party talk are not labeled")
        return out

    def _get_direction(self, post: dict, parent_uri: str) -> str:
        # reuse the stage 2 label if this reply was in the sample
        directedness = self._evidence[parent_uri].directedness
        if directedness and post["uri"] in directedness.directions:
            return directedness.directions[post["uri"]]
        kind = "reply" if post["reply_parent_uri"] == parent_uri else "quote"
        context = self._evidence[parent_uri].post["context"]
        return self.classifier.classify(context, [post["text"]], [kind])[0]


if __name__ == "__main__":
    import argparse
    import json

    from dotenv import load_dotenv

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Label one Bluesky post URL")
    parser.add_argument("url")
    parser.add_argument("--input-dir", default="labeler-inputs/pile-on")
    parser.add_argument("--mode", default="auto", choices=["auto", "live", "replay"])
    parser.add_argument("--cache-dir", default=None, help="fixture folder (default: fixtures/)")
    parser.add_argument("--no-nli", action="store_true", help="keyword fallback for stage 2 (no torch)")
    parser.add_argument("--stage2", default="nli", choices=["nli", "llm"],
                        help="stage 2 classifier (default: nli, the local model). llm = Claude: opt-in, "
                             "sends post and reply text to Anthropic's API and needs ANTHROPIC_API_KEY "
                             "unless answers are cached in <cache-dir>/llm/")
    parser.add_argument("--llm-model", default=None, help="Claude model for --stage2 llm")
    args = parser.parse_args()

    client = None
    if args.mode != "replay":
        from pileon.session import login
        load_dotenv(override=True)
        client = login()
    labeler = PolicyProposalLabeler(client, args.input_dir, cache_mode=args.mode, cache_dir=args.cache_dir,
                                    use_nli=not args.no_nli, stage2=args.stage2, llm_model=args.llm_model)
    try:
        print(json.dumps(labeler.explain(args.url), indent=2, ensure_ascii=False, default=str))
    except CacheMiss as exc:
        raise SystemExit(f"error: {exc}")
