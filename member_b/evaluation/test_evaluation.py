"""
Automated tests for Member B's dataset, evaluation, baseline, benchmark and collection code.

    python -m pytest evaluation/ -q

Covers: schema validation, missing/malformed records, duplicates, timestamp ordering,
scenario grouping, metric correctness, prediction alignment, dev/held-out separation,
missing predictions, timing/network measurement, label-leak prevention, and regression
tests for the discovery.py bugs.
"""
from __future__ import annotations

import http.server
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "evaluation"), str(ROOT / "src"), str(ROOT)]

import baselines  # noqa: E402
import metrics as M  # noqa: E402
from labeler_adapter import (LABEL_COLUMNS, aggregate_post_labels, normalize_output,  # noqa: E402
                             scenario_records, wrap_per_post)
from schema import (POST_FIELDS, load_csv, parse_ts, validate_posts,  # noqa: E402
                    validate_scenarios)


# ------------------------------------------------------------------ fixtures
@pytest.fixture(scope="module")
def posts():
    return load_csv(ROOT / "data.csv")


@pytest.fixture(scope="module")
def scen():
    return load_csv(ROOT / "scenario_labels.csv")


def tiny_posts() -> pd.DataFrame:
    """Two-scenario minimal frame in full schema."""
    base = {c: "" for c in POST_FIELDS}
    rows = []
    for sid, gt in (("X1", "pile_on"), ("X2", "not_pile_on")):
        common = dict(base, scenario_id=sid, target_id=f"t:{sid}", ground_truth=gt, category="C01",
                      bucket="clear_pile_on", source="synthetic", split="dev", collection_method="synthetic_scripted",
                      observed_at="2026-01-01T00:00:00Z", label_source="designer_intended", group_id=sid,
                      author_relationship_to_target="unknown")
        rows.append(dict(common, post_id=f"{sid}:r", author_id=f"t:{sid}", interaction_type="root",
                         timestamp="2026-01-01T00:00:00Z", text="root", author_relationship_to_target="self"))
        rows.append(dict(common, post_id=f"{sid}:b", author_id="a2", interaction_type="reply",
                         timestamp="", text="late unknown", reply_to_id=f"{sid}:r",
                         personal_attack="Yes", directed_at_target="Yes"))
        rows.append(dict(common, post_id=f"{sid}:a", author_id="a1", interaction_type="reply",
                         timestamp="2026-01-01T00:05:00Z", text="you idiot", reply_to_id=f"{sid}:r",
                         personal_attack="Yes", directed_at_target="Yes"))
    return pd.DataFrame(rows, columns=POST_FIELDS)


# ------------------------------------------------------------------ 1. schema / parsing
def test_dataset_files_validate(posts, scen):
    assert validate_posts(posts) == []
    assert validate_scenarios(scen) == []


def test_dataset_size_and_counts(posts, scen):
    assert len(posts) >= 150, "assignment asks for ~150 posts"
    assert len(scen) >= 40, "need enough independent scenarios"
    assert set(posts.scenario_id) == set(scen.scenario_id)


def test_core_columns_first_in_assignment_order(posts):
    assert list(posts.columns[:8]) == ["scenario_id", "post_id", "target_id", "author_id", "timestamp",
                                      "text", "reply_to_id", "ground_truth"]


def test_missing_column_detected():
    df = tiny_posts().drop(columns=["text"])
    assert any("missing columns" in e for e in validate_posts(df))


# ------------------------------------------------------------------ 2. missing / malformed
@pytest.mark.parametrize("col,val,needle", [
    ("timestamp", "yesterday", "bad timestamp"),
    ("timestamp", "2026-01-01T00:00:00", "bad timestamp"),          # naive timestamps rejected
    ("ground_truth", "maybe", "ground_truth"),
    ("interaction_type", "repost", "interaction_type"),
    ("author_relationship_to_target", "stranger", "author_relationship_to_target"),
    ("post_id", "", "empty post_id"),
])
def test_malformed_values_flagged(col, val, needle):
    df = tiny_posts()
    df.loc[1, col] = val
    errs = validate_posts(df)
    assert any(needle in e for e in errs), errs


def test_dangling_reply_flagged():
    df = tiny_posts()
    df.loc[1, "reply_to_id"] = "nowhere"
    assert any("reply_to_id" in e for e in validate_posts(df))


def test_missing_author_and_timestamp_allowed():
    df = tiny_posts()
    df.loc[1, "author_id"] = ""
    assert validate_posts(df) == []


def test_synthetic_rows_cannot_have_real_urls():
    df = tiny_posts()
    df.loc[0, "post_url"] = "https://bsky.app/profile/x/post/y"
    assert any("synthetic" in e for e in validate_posts(df))


def test_designer_labels_cannot_claim_human_review(scen):
    bad = scen.copy()
    bad.loc[0, "review_status"] = "Reviewed"
    if bad.loc[0, "label_source"] == "designer_intended":
        assert any("Pending" in e for e in validate_scenarios(bad))


# ------------------------------------------------------------------ 3. duplicates
def test_duplicate_post_ids_flagged():
    df = tiny_posts()
    df = pd.concat([df, df.iloc[[1]]], ignore_index=True)
    assert any("duplicate post_id" in e for e in validate_posts(df))


def test_no_near_duplicates_across_splits(posts):
    from prepare_dataset import near_duplicates_across_splits
    assert near_duplicates_across_splits(posts) == []


def test_near_duplicate_detector_works():
    from prepare_dataset import near_duplicates_across_splits
    df = pd.DataFrame({"post_id": ["a", "b"], "split": ["dev", "heldout"],
                       "text": ["Scammer. Refund everyone or log off right now!!",
                                "scammer refund everyone or log off right now"]})
    assert len(near_duplicates_across_splits(df)) == 1


# ------------------------------------------------------------------ 4. timestamps / 5. grouping
def test_parse_ts():
    assert parse_ts("") is None
    assert parse_ts("2026-01-01T00:00:00Z").tzinfo is not None
    with pytest.raises(ValueError):
        parse_ts("2026-01-01T00:00:00")


def test_records_sorted_by_time_unknown_last():
    recs = scenario_records(tiny_posts())
    ids = [p["post_id"] for p in recs[0]["posts"]]
    assert ids == ["X1:r", "X1:a", "X1:b"]


def test_grouping_one_record_per_scenario(posts, scen):
    recs = scenario_records(posts)
    assert len(recs) == len(scen)
    assert sum(len(r["posts"]) for r in recs) == len(posts)
    for r in recs:
        assert {p["scenario_id"] for p in r["posts"]} == {r["scenario_id"]}


def test_predictor_never_sees_labels(posts):
    for r in scenario_records(posts):
        for p in r["posts"]:
            assert not (set(p) & LABEL_COLUMNS), set(p) & LABEL_COLUMNS


# ------------------------------------------------------------------ 6. metric correctness
def test_confusion_metrics_hand_computed():
    gold = {"a": "pile_on", "b": "pile_on", "c": "pile_on", "d": "not_pile_on", "e": "not_pile_on",
            "f": "not_pile_on", "g": "not_pile_on"}
    pred = {"a": "pile_on", "b": "pile_on", "c": "not_pile_on", "d": "pile_on", "e": "not_pile_on",
            "f": "not_pile_on", "g": "not_pile_on"}
    m = M.evaluate(gold, pred).confusion.metrics()
    assert (m["tp"], m["fp"], m["tn"], m["fn"]) == (2, 1, 3, 1)
    assert m["accuracy"] == round(5 / 7, 4)
    assert m["precision"] == round(2 / 3, 4)
    assert m["recall"] == round(2 / 3, 4)
    assert m["f1"] == round(2 / 3, 4)
    assert m["false_positive_rate"] == 0.25
    assert m["false_negative_rate"] == round(1 / 3, 4)


def test_zero_denominators_are_none():
    m = M.evaluate({"a": "not_pile_on"}, {"a": "not_pile_on"}).confusion.metrics()
    assert m["precision"] is None and m["recall"] is None and m["f1"] is None
    assert m["accuracy"] == 1.0


def test_wilson_and_kappa_known_values():
    lo, hi = M.wilson(8, 10)
    assert lo == pytest.approx(0.4902, abs=1e-3) and hi == pytest.approx(0.9433, abs=1e-3)
    assert M.wilson(0, 0) is None
    assert M.cohen_kappa(["Y", "Y", "N", "N"], ["Y", "Y", "N", "N"]) == 1.0
    # classic example: po=0.7, pe=0.5 -> kappa=0.4
    a = ["Y"] * 5 + ["N"] * 5
    b = ["Y"] * 4 + ["N"] + ["Y"] * 2 + ["N"] * 3
    assert M.cohen_kappa(a, b) == 0.4


def test_uncertain_gold_excluded_and_reported():
    r = M.evaluate({"a": "pile_on", "u": "uncertain"}, {"a": "pile_on", "u": "review"})
    assert r.confusion.n == 1
    assert r.on_uncertain == {"review": 1}


@pytest.mark.parametrize("policy,expected", [("exclude", (1, 0, 0, 0)), ("positive", (2, 0, 0, 0)),
                                             ("negative", (1, 0, 0, 1))])
def test_abstain_policies(policy, expected):
    r = M.evaluate({"a": "pile_on", "b": "pile_on"}, {"a": "pile_on", "b": "review"}, abstain_policy=policy)
    c = r.confusion
    assert (c.tp, c.fp, c.tn, c.fn) == expected


def test_invalid_prediction_value_rejected():
    with pytest.raises(ValueError):
        M.evaluate({"a": "pile_on"}, {"a": "yes"})


# ------------------------------------------------------------------ 7. alignment / 9. missing predictions
def test_alignment_ignores_order_and_unknown_ids():
    gold = {"a": "pile_on", "b": "not_pile_on"}
    r1 = M.evaluate(gold, {"b": "not_pile_on", "a": "pile_on", "zzz": "pile_on"})
    assert (r1.confusion.tp, r1.confusion.tn) == (1, 1)
    assert r1.counts["predictions_for_unknown_ids"] == 1


def test_missing_prediction_is_error_not_negative():
    gold = {"a": "pile_on", "b": "not_pile_on"}
    r = M.evaluate(gold, {})
    assert (r.confusion.fn, r.confusion.fp, r.confusion.tn) == (1, 1, 0)   # never a free TN
    assert r.counts["missing_prediction"] == 2
    r2 = M.evaluate(gold, {}, missing_policy="exclude")
    assert r2.confusion.n == 0 and r2.counts["coverage"] == 0.0


def test_predictor_crash_or_none_becomes_missing():
    from evaluate import run_predictor
    recs = scenario_records(tiny_posts())

    def flaky(rec):
        if rec["scenario_id"] == "X1":
            raise RuntimeError("boom")
        return None
    labels, _, _, _, errors = run_predictor(flaky, recs)
    assert labels == {} and len(errors) == 2


def test_normalize_output_rejects_bad_labels():
    assert normalize_output("pile_on")["label"] == "pile_on"
    with pytest.raises(ValueError):
        normalize_output({"label": "harassment"})


def test_per_post_aggregation():
    pl = {"r": [], "x": ["potential-pile-on"], "y": []}
    assert aggregate_post_labels(pl, {"r"}, "any") == "pile_on"
    assert aggregate_post_labels(pl, {"r"}, "root") == "not_pile_on"
    assert aggregate_post_labels({"r": ["needs-review"]}, {"r"}, "any") == "review"
    pred = wrap_per_post(lambda post: ["potential-pile-on"] if "idiot" in post["text"] else [])
    assert pred(scenario_records(tiny_posts())[0])["label"] == "pile_on"


# ------------------------------------------------------------------ 8. split separation
def test_scenarios_and_groups_in_one_split(posts, scen):
    assert (posts.groupby("scenario_id").split.nunique() == 1).all()
    assert (scen.groupby("group_id").split.nunique() == 1).all()


def test_split_files_disjoint_and_match_freeze(scen):
    dev = load_csv(ROOT / "datasets/development/scenario_labels_dev.csv")
    held = load_csv(ROOT / "datasets/held_out/scenario_labels_heldout.csv")
    assert not set(dev.scenario_id) & set(held.scenario_id)
    frozen = json.loads((ROOT / "datasets/held_out/FROZEN.json").read_text())["scenario_split"]
    assert {s: sp for s, sp in zip(scen.scenario_id, scen.split)} == {s: frozen[s] for s in scen.scenario_id}


def test_heldout_fraction_reasonable(scen):
    frac = (scen.split == "heldout").mean()
    assert 0.2 <= frac <= 0.35


def test_member_a_heldout_file_has_no_labels():
    blind = load_csv(ROOT / "datasets/for_member_a/data_heldout_UNLABELED.csv")
    for c in ("ground_truth", "personal_attack", "directed_at_target", "category", "bucket"):
        assert (blind[c] == "").all(), c


def test_split_is_deterministic():
    from prepare_dataset import add_scenario_counts, assign_splits, synthetic_rows
    p, s = synthetic_rows()
    sdf = add_scenario_counts(pd.DataFrame(p), pd.DataFrame(s))
    assert assign_splits(sdf) == assign_splits(sdf)


def test_baselines_tuned_on_dev_only():
    frozen = json.loads((ROOT / "results/metrics/frozen_thresholds.json").read_text())
    assert "dev split only" in frozen["tuned_on"]
    dev = load_csv(ROOT / "datasets/development/scenario_labels_dev.csv")
    n_dev_decided = int((dev.pile_on != "Uncertain").sum())
    for b in frozen["baselines"].values():
        assert b["dev_metrics"]["n"] == n_dev_decided


def test_baseline_thresholds_apply():
    rec = scenario_records(tiny_posts())[0]       # 2 interactions, 2 authors, 1 hostile
    assert baselines.make_baseline("volume", {"V": 2})(rec)["label"] == "pile_on"
    assert baselines.make_baseline("volume", {"V": 3})(rec)["label"] == "not_pile_on"
    assert baselines.make_baseline("volume_authors", {"V": 2, "A": 3})(rec)["label"] == "not_pile_on"
    assert baselines.make_baseline("hostile_lexicon", {"H": 1})(rec)["label"] == "pile_on"


# ------------------------------------------------------------------ 10. performance measurement
def test_percentile():
    assert M.percentile([1, 2, 3, 4], 50) == 2.5
    assert M.percentile([5], 95) == 5
    assert M.percentile([], 50) is None


def test_timing_captures_known_delay():
    from evaluate import run_predictor
    recs = scenario_records(tiny_posts())

    def slow(rec):
        time.sleep(0.02)
        return "not_pile_on"
    _, _, _, timings, _ = run_predictor(slow, recs)
    assert all(0.018 <= t < 0.5 for t in timings.values())


def test_net_counter_counts_http_calls():
    from benchmark import NetCounter

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b"ok")

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    import urllib.request
    with NetCounter() as n:
        urllib.request.urlopen(f"http://127.0.0.1:{srv.server_port}/").read()
    srv.server_close()
    assert n.calls == 1


# ------------------------------------------------------------------ discovery.py regressions
def _fake_client(rel=None):
    rel = rel or []
    return NS(app=NS(bsky=NS(graph=NS(get_relationships=lambda p: NS(relationships=rel)),
                             actor=NS(get_profiles=lambda p: NS(profiles=[])))))


def _items(n=8):
    return [{"kind": "reply", "did": f"d{i}", "handle": f"h{i}", "text": "you are pathetic, log off",
             "created_at": f"2026-01-01T00:{i:02d}:00Z", "uri": f"u{i}"} for i in range(n)]


def test_patched_discovery_no_crash_on_image_post():
    import discovery_patched as dp
    ctx = {"author": "t", "text": "lol", "has_embed": True, "quoted_text": "", "alt": ""}
    r = dp.score_swarm(_fake_client(), "t", _items(), dp.Hostility(),
                       directed=lambda c, t, k: ["poster"] * len(t), context=ctx)
    assert r["category"] == "context_limited_review"


def test_original_discovery_bug_still_documented():
    """discovery.py is intentionally left unmodified; this documents bug B1 for its owner."""
    import discovery as d
    ctx = {"author": "t", "text": "lol", "has_embed": True, "quoted_text": "", "alt": ""}
    with pytest.raises(UnboundLocalError):
        d.score_swarm(_fake_client(), "t", _items(), d.Hostility(),
                      directed=lambda c, t, k: ["poster"] * len(t), context=ctx)


def test_patched_parse_time_handles_naive():
    import discovery_patched as dp
    items = _items(3) + [dict(_items(1)[0], did="x", created_at="2026-01-01T00:30:00")]
    assert dp.max_in_window(items)[0] >= 1


# ------------------------------------------------------------------ collector helpers (offline)
def test_collector_helpers():
    import collect_data as cd
    assert cd.uri_to_url("at://did:plc:abc/app.bsky.feed.post/3kx") == "https://bsky.app/profile/did:plc:abc/post/3kx"
    assert cd.embedded_uri({"embed": {"record": {"uri": "at://q"}}}) == "at://q"
    assert cd.embedded_uri({"embed": {"record": {"record": {"uri": "at://q2"}}}}) == "at://q2"
    rec = {"facets": [{"features": [{"$type": "app.bsky.richtext.facet#mention", "did": "did:x"}]}]}
    assert cd.mentioned_dids(rec) == ["did:x"]
    post = {"uri": "at://did:a/app.bsky.feed.post/1", "author": {"did": "did:a"},
            "record": {"text": "hi", "createdAt": "2026-01-01T00:00:00Z",
                       "embed": {"record": {"uri": "at://other"}}}}
    r = cd.to_record(post, "reply", "S", "did:t", "now", "manual_url")
    assert r["quoted_post_id"] == ""                      # only quotes carry quoted_post_id
    assert cd.to_record(post, "quote", "S", "did:t", "now", "manual_url")["quoted_post_id"] == "at://other"


def test_relationship_lookup_failure_is_unknown_not_stranger():
    import collect_data as cd

    class FailingClient:
        def get(self, method, params):
            return None, "error_500"
    recs = [{"author_id": "did:a", "target_id": "did:t"}, {"author_id": "did:t", "target_id": "did:t"}]
    cd.enrich_relationships(FailingClient(), recs)
    assert recs[0]["author_relationship_to_target"] == "unknown"
    assert recs[1]["author_relationship_to_target"] == "self"


def test_pseudonymize_stable_and_nonreversible():
    import collect_data as cd
    a, b = cd.pseudonymize("did:plc:x", "salt"), cd.pseudonymize("did:plc:x", "salt")
    assert a == b and "did:plc:x" not in a and cd.pseudonymize("", "s") == ""


# ------------------------------------------------------------------ Member A integration (adapter shapes)
@pytest.mark.parametrize("source,expected", [
    ("def predict_scenario(posts):\n    return 'pile_on' if len(posts) > 2 else 'not_pile_on'\n", "pile_on"),
    ("class PolicyProposalLabeler:\n    def __init__(self, threshold=2):\n        self.t = threshold\n"
     "    def predict_scenario(self, posts):\n        return {'label': 'review', 'score': 0.5}\n", "review"),
    ("def moderate_post(post):\n    return ['potential-pile-on'] if 'idiot' in post['text'] else []\n", "pile_on"),
])
def test_member_a_adapter_shapes(tmp_path, source, expected):
    from labeler_adapter import load_member_a
    f = tmp_path / "policy_proposal_labeler.py"
    f.write_text(source)
    predict = load_member_a(f)
    out = normalize_output(predict(scenario_records(tiny_posts())[0]))
    assert out["label"] == expected


def test_member_a_missing_file_is_explicit(tmp_path):
    from labeler_adapter import load_member_a
    with pytest.raises(FileNotFoundError):
        load_member_a(tmp_path / "policy_proposal_labeler.py")
