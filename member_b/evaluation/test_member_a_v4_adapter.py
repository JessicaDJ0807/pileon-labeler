"""
Tests for the Member A v4 integration (evaluation/run_member_a_v4.py). They use Member A's labeler
with its keyword fallback (no torch needed), so they check the ADAPTER, not the NLI model.

    python -m pytest evaluation/test_member_a_v4_adapter.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from member_a_paths import A_ROOT as A4  # noqa: E402

pytestmark = pytest.mark.skipif(not (A4 / "policy_proposal_labeler.py").exists(), reason="pileon-labeler/ not present")
sys.path.insert(0, str(ROOT / "evaluation"))


@pytest.fixture(scope="module")
def heldout(tmp_path_factory):
    pytest.importorskip("atproto")
    import run_member_a_v4 as R
    from evaluate import load_split
    from labeler_adapter import LABEL_COLUMNS, scenario_records
    posts, scen = load_split("heldout")
    records = [R.fill_missing_authors(r) for r in scenario_records(posts)]
    cache = tmp_path_factory.mktemp("fx")
    index = R.build_fixtures(records, dict(zip(scen.scenario_id, scen.target_type)), cache)
    lab = R.PolicyProposalLabeler(None, str(A4 / "labeler-inputs" / "pile-on"), cache_mode="replay",
                                  cache_dir=str(cache), use_nli=False)
    pred = R.V4Predictor(lab, index)
    outs = {r["scenario_id"]: pred(r) for r in records}
    return {"R": R, "posts": posts, "scen": scen, "records": records, "index": index, "pred": pred,
            "outs": outs, "label_cols": LABEL_COLUMNS, "lab": lab}


def test_records_are_label_free(heldout):
    for rec in heldout["records"]:
        for p in rec["posts"]:
            assert not (set(p) & heldout["label_cols"]), "ground truth leaked into the predictor input"


def test_every_direct_interaction_is_converted(heldout):
    scen = heldout["scen"].set_index("scenario_id")
    for sid, info in heldout["index"].items():
        assert len(info["interactions"]) == int(scen.loc[sid, "n_interactions"])
        assert info["unconverted"] == []


def test_replay_only_no_network(heldout):
    assert heldout["lab"].gateway.mode == "replay"
    assert heldout["lab"].gateway.stats.api_calls == 0


def test_volume_gate_matches_member_a_threshold(heldout):
    scen = heldout["scen"].set_index("scenario_id")
    for sid, tr in heldout["pred"].traces.items():
        small = int(scen.loc[sid, "n_interactions"]) < 10
        assert (tr["roots"][0]["category"] == "low_activity") == small


def test_post_labels_cover_every_post(heldout):
    for sid, out in heldout["outs"].items():
        info = heldout["index"][sid]
        assert set(out["post_labels"]) == {r for r, _ in info["roots"]} | {p for p, _ in info["interactions"]}


def test_reply_ground_truth_independent_definition(heldout):
    gt = heldout["R"].reply_ground_truth(heldout["posts"], heldout["scen"])
    pile = dict(zip(heldout["scen"].scenario_id, heldout["scen"].pile_on))
    posts = heldout["posts"].set_index("post_id")
    for pid, g in gt.items():
        if g == "pile_on":
            r = posts.loc[pid]
            assert pile[r.scenario_id] == "Yes" and r.personal_attack == "Yes" and r.directed_at_target == "Yes"
            assert r.author_relationship_to_target in ("none", "unknown")


def test_saved_nli_heldout_results_consistent():
    f = ROOT / "results" / "member_a_v4" / "A_v4_nli_heldout_summary.json"
    if not f.exists():
        pytest.skip("NLI held-out run not executed yet")
    s = json.loads(f.read_text())
    assert s["labeler"].startswith("Member A v4") and "nli:" in s["labeler"]
    assert s["cost"]["api_calls"] == 0
    m = s["potential_pile_on_review_as_negative"]
    assert m["tp"] + m["fn"] == 6 and m["fp"] + m["tn"] == 8      # 14 decided held-out scenarios
