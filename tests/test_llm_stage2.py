"""LLM stage 2 with a fake Anthropic client: request shape, parsing, cache, fallback."""

import json
from types import SimpleNamespace

import pytest

pytest.importorskip("anthropic")   # optional dependency; the default NLI path does not need it

from pileon.llm_directedness import LLMDirectednessClassifier

CTX = {"author": "target.test", "text": "my post", "quoted_author": None, "quoted_text": "",
       "alt": "", "has_embed": False}


class FakeMessages:
    def __init__(self, answer_fn, stop_reason="end_turn"):
        self.answer_fn, self.stop_reason, self.calls = answer_fn, stop_reason, []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        prompt = kwargs["messages"][0]["content"]
        n = prompt.count("<response id=")
        body = json.dumps({"items": [self.answer_fn(i, prompt) for i in range(n)]})
        return SimpleNamespace(stop_reason=self.stop_reason,
                               content=[SimpleNamespace(type="text", text=body)],
                               usage=SimpleNamespace(input_tokens=100, output_tokens=20))


def fake_client(answer_fn, **kw):
    return SimpleNamespace(beta=SimpleNamespace(messages=FakeMessages(answer_fn, **kw)))


def answer(i, prompt):
    labels = ["poster", "critique", "mockery"]
    return {"id": i, "label": labels[i % 3], "clear_attack": i % 3 == 0}


def test_batches_parses_and_caches(tmp_path):
    client = fake_client(answer)
    clf = LLMDirectednessClassifier(cache_dir=str(tmp_path), client=client, batch_size=2)
    texts = ["you are a clown", "the data says otherwise", "lol"]
    assert clf.classify(CTX, texts, ["reply"] * 3) == ["poster", "critique", "poster"]
    calls = client.beta.messages.calls
    assert len(calls) == 2                              # 3 items, batch size 2
    assert calls[0]["output_config"]["format"]["type"] == "json_schema"
    assert "fallbacks" in calls[0]

    # a new classifier reads the disk cache and makes no request
    again = LLMDirectednessClassifier(cache_dir=str(tmp_path), client=fake_client(answer), batch_size=2)
    assert again.classify(CTX, texts, ["reply"] * 3) == ["poster", "critique", "poster"]
    assert again.client.beta.messages.calls == []


def test_confident_attack_uses_model_flag(tmp_path):
    clf = LLMDirectednessClassifier(cache_dir=str(tmp_path), client=fake_client(
        lambda i, p: {"id": i, "label": "poster", "clear_attack": "clown" in p}))
    assert clf.is_confident_attack(CTX, "you are a clown", "reply")
    assert not clf.is_confident_attack(CTX, "are you serious", "reply")


def test_refusal_falls_back_to_keywords_and_is_not_cached(tmp_path):
    clf = LLMDirectednessClassifier(cache_dir=str(tmp_path), client=fake_client(answer, stop_reason="refusal"))
    assert clf.classify(CTX, ["the evidence says otherwise"], ["reply"]) == ["critique"]
    assert clf.usage["fallback_items"] == 1
    assert json.loads(clf.cache_path.read_text()) == {}
