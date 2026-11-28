"""Offline tests on synthetic fixtures (replay mode, keyword fallback)."""

import json
from dataclasses import replace

import pytest

from pileon import config
from pileon.bsky_api import BlueskyGateway, CacheMiss
from pileon.config import Category
from pileon.signals import biggest_burst, public_figure_reason
from pileon.text_rules import is_dunk, parse_time, redact_handles
from policy_proposal_labeler import PolicyProposalLabeler
from test_policy_labeler import compute_metrics
from tests.synthetic import Scenario, build_scenarios, seed_fixtures


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    cache = tmp_path_factory.mktemp("fixtures")
    scenarios, rows = build_scenarios()
    seed_fixtures(cache, scenarios)
    return cache, {s.name: s for s in scenarios}, rows


def make_labeler(cache, **kwargs):
    return PolicyProposalLabeler(None, "labeler-inputs/pile-on", cache_mode="replay", cache_dir=cache,
                                 use_nli=False, **kwargs)


def target_url(world, name):
    return world[1][name].target["url"]


def test_every_synthetic_row_matches_its_expected_labels(world):
    cache, _, rows = world
    labeler = make_labeler(cache)
    for row in rows:
        assert sorted(labeler.moderate_post(row["URL"])) == sorted(json.loads(row["Labels"])), row


@pytest.mark.parametrize("name, category", [
    ("clear_pile_on", Category.PILE_ON),
    ("supportive_viral", Category.SUPPORTIVE),
    ("funny_viral", Category.NOT_DIRECTED),
    ("public_official", Category.BACKLASH),
    ("sustained_official", Category.SUSTAINED),
    ("third_party_screenshot", Category.NOT_DIRECTED),
    ("image_only", Category.CONTEXT_LIMITED),
    ("low_activity", Category.LOW_ACTIVITY),
    ("in_network_fight", Category.NO_SWARM),
    ("heated_criticism", Category.BACKLASH),
])
def test_target_categories(world, name, category):
    labeler = make_labeler(world[0])
    assert labeler.explain(target_url(world, name))["as_target"]["category"] == category


def test_mass_pile_on_is_labeled_either_by_share_or_by_volume(world):
    trace = make_labeler(world[0]).explain(target_url(world, "mass_pile_on"))
    assert trace["as_target"]["category"] in {Category.PILE_ON, Category.MASS_PILE_ON}
    assert trace["labels"] == [config.LABEL_TARGET]


def test_review_cases_go_to_the_review_queue_not_a_public_label(world):
    labeler = make_labeler(world[0])
    for name in ("public_official", "image_only", "heated_criticism"):
        url = target_url(world, name)
        assert labeler.moderate_post(url) == []
        assert url in labeler.review_queue


def test_image_only_post_does_not_crash(world):
    make_labeler(world[0]).moderate_post(target_url(world, "image_only"))


def test_public_figure_rule_is_what_keeps_the_mp_case_in_review(world):
    lax = replace(config.DEFAULT_THRESHOLDS, label_share_public=0.10)
    assert make_labeler(world[0], thresholds=lax).moderate_post(target_url(world, "public_official")) \
        == [config.LABEL_TARGET]


def test_copy_paste_cluster_is_reported(world):
    trace = make_labeler(world[0]).explain(target_url(world, "copy_paste_brigade"))
    assert any("copy-paste" in r for r in trace["as_target"]["reasons"])


def test_low_activity_post_costs_no_bundle_fetch(world):
    labeler = make_labeler(world[0])
    labeler.moderate_post(target_url(world, "low_activity"))
    assert not any(ns == "interactions" for ns, _ in labeler.gateway._memo)


def test_repeat_check_only_runs_for_borderline_cases(world):
    labeler = make_labeler(world[0])
    labeler.moderate_post(target_url(world, "clear_pile_on"))
    assert not any(ns == "history" for ns, _ in labeler.gateway._memo)


def test_participant_labels_follow_the_policy(world):
    labeler = make_labeler(world[0])
    sc = world[1]["clear_pile_on"]
    posts = {p["text"]: p for p, _, _ in sc.replies}
    attack = posts["you are a pathetic clown"]
    dunk = posts["lol"]
    critique = posts["I disagree, the evidence on pineapple is mixed"]
    assert labeler.moderate_post(attack["url"]) == [config.LABEL_REPLY]
    assert labeler.moderate_post(dunk["url"]) == [config.LABEL_REPLY]
    assert labeler.moderate_post(critique["url"]) == []
    trace = labeler.explain(critique["url"])
    assert trace["as_participant"]["direction"] == "critique"


def test_dunk_detection():
    assert is_dunk("lol") and is_dunk("this you?") and is_dunk("🤡🤡") and is_dunk("@someone lmaooo")
    assert not is_dunk("lol that's a great point, thanks")


def test_parse_time_handles_nanoseconds_and_garbage():
    assert parse_time("2026-11-03T07:44:38.988123456Z") is not None
    assert parse_time("not a date") is None and parse_time(None) is None


def test_burst_counts_distinct_accounts_in_window():
    items = [{"did": f"d{i % 3}", "created_at": f"2026-11-03T07:{i:02d}:00Z"} for i in range(10)]
    assert biggest_burst(items)[0] == 3


def test_public_figure_detection():
    assert public_figure_reason({"handle": "a", "description": "Labour MP for Banbury"})
    assert public_figure_reason({"handle": "a", "verified": True})
    assert public_figure_reason({"handle": "a", "followers_count": 80_000})
    assert public_figure_reason({"handle": "a", "description": "I make mp3 remixes"}) is None


def test_redaction():
    assert redact_handles("thanks @alice.bsky.social and @bob") == "thanks @[redacted] and @[redacted]"


def test_replay_mode_never_touches_the_network(tmp_path):
    gateway = BlueskyGateway(None, tmp_path, mode="replay")
    with pytest.raises(CacheMiss):
        gateway.get_post("at://did:plc:x/app.bsky.feed.post/y")


def test_fixture_roundtrip(tmp_path):
    seed_fixtures(tmp_path, [Scenario("roundtrip", "hello")])
    gateway = BlueskyGateway(None, tmp_path, mode="replay")
    assert gateway.get_post("at://did:plc:roundtrip/app.bsky.feed.post/target")["text"] == "hello"


def test_metrics():
    rows = [
        {"expected": ["potential-pile-on"], "predicted": ["potential-pile-on"], "case_type": "a"},
        {"expected": [], "predicted": ["potential-pile-on"], "case_type": "a"},
        {"expected": ["pile-on-reply"], "predicted": [], "case_type": "b"},
        {"expected": [], "predicted": [], "case_type": "b"},
    ]
    m = compute_metrics(rows)
    assert m["exact_match_accuracy"] == 0.5
    assert m["any_label"]["precision"] == 0.5 and m["any_label"]["recall"] == 0.5
    assert m["per_label"]["potential-pile-on"]["false_positive_rate"] == pytest.approx(1 / 3, abs=1e-3)


def _evidence(share_attack, n_strangers, critique=0.0, third_party=0.0, public=None):
    from pileon.policy import DirectednessEvidence, PostEvidence, RepeatEvidence
    from pileon.signals import BehaviorSignals
    post = {"uri": "at://x/app.bsky.feed.post/y", "reply_count": n_strangers, "quote_count": 0,
            "context": {}, "author_did": "did:plc:x"}
    behavior = BehaviorSignals(n_accounts=n_strangers, n_strangers=n_strangers, stranger_ratio=1.0, score=6)
    d = DirectednessEvidence(sample_size=min(n_strangers, 60), counts={"poster": 10}, attack_share=share_attack,
                             mockery_share=0.0, critique_share=critique, support_share=0.0,
                             third_party_share=third_party, total_strangers=n_strangers, directions={},
                             abusive_dids=[], backend="test")
    return PostEvidence(post=post, behavior=behavior, public_figure=public, directedness=d,
                        repeat=RepeatEvidence(checked_posts=0))


def test_small_heated_argument_is_not_a_pile_on():
    # high share but only ~5 attackers
    from pileon.policy import decide
    assert decide(_evidence(0.42, 12)).labels == []


def test_prompt_post_with_mostly_third_party_replies_skips_mass_shortcut():
    # prompt post: "you" isn't the poster
    from pileon.policy import decide
    decision = decide(_evidence(0.13, 3000, critique=0.04, third_party=0.55))
    assert decision.labels == [] and decision.category != Category.MASS_PILE_ON


def test_share_just_above_new_threshold_is_labeled():
    # 26% share, ~66 attackers
    from pileon.policy import decide
    assert decide(_evidence(0.26, 250, critique=0.41, third_party=0.33)).labels == [config.LABEL_TARGET]


# --- directed-abuse rules added after error analysis on data.csv ---------------------------

from pileon.directedness import DirectednessClassifier as _DC  # noqa: E402

_CTX = {"author": "target.test", "text": "my post", "quoted_author": None, "quoted_text": "",
        "alt": "", "has_embed": False}
_LOW = {"attack": 0.1, "critique": 0.9, "other": 0.1, "support": 0.0}


def test_hostile_text_overrides_model_critique():
    assert _DC._pick_label("shut the fuck up", "reply", _LOW, _CTX) == "poster"
    assert _DC._pick_label("You cant eat graphics cards dumbshit", "reply", _LOW, _CTX) == "poster"


def test_hostile_text_about_someone_else_stays_third_party():
    ctx = dict(_CTX, has_embed=True)
    assert _DC._pick_label("he is a dumbass", "quote", _LOW, ctx) != "poster"


def test_quote_dunk_is_mockery_but_reply_critique_is_not():
    assert _DC._pick_label("worst take of the day 🤡", "quote", _LOW, _CTX) == "mockery"
    assert _DC._pick_label("I disagree with the data here", "quote", _LOW, _CTX) == "critique"


def test_single_reply_needs_confident_attack():
    clf = _DC(use_nli=False)
    clf.pipe = lambda inputs, candidate_labels, **kw: [
        {"labels": candidate_labels, "scores": [0.72, 0.9, 0.1, 0.0]} for _ in inputs]
    # mid attack score, no insult: counted at post level but not labeled on its own
    assert clf.classify(_CTX, ["are you kidding me"], ["reply"]) == ["poster"]
    assert not clf.is_confident_attack(_CTX, "are you kidding me", "reply")
    assert clf.is_confident_attack(_CTX, "you are a pathetic clown", "reply")
