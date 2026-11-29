"""
Tests for the audit of Member A's evaluation (read-only scripts).

    python -m pytest evaluation/test_member_a_audit.py -q
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from member_a_paths import A_ROOT as A4, REAL_DATA, V3_DIR as A  # noqa: E402

sys.path.insert(0, str(ROOT / "evaluation"))

pytestmark = pytest.mark.skipif(not REAL_DATA.exists(), reason="real data.csv not present (shared privately)")


def _hashes():
    files = [p for p in sorted(A.iterdir()) if p.is_file()] if A.exists() else []
    if A4.exists():   # Member A's v4 repository: source + results must stay untouched too
        files += [p for p in sorted(A4.rglob("*")) if p.is_file() and ROOT not in p.parents
                  and not any(x in p.parts for x in (".git", "__pycache__", ".pytest_cache"))
                  and not any(x.startswith(".venv") for x in p.parts)]
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


@pytest.fixture(scope="module")
def outputs():
    before = _hashes()
    for script in ("audit_member_a_data.py", "verify_member_a_metrics.py"):
        r = subprocess.run([sys.executable, str(ROOT / "evaluation" / script)], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
    after = _hashes()
    return {"before": before, "after": after,
            "audit": json.loads((ROOT / "results/member_a_dataset_audit.json").read_text()),
            "verif": json.loads((ROOT / "results/member_a_metrics_verification.json").read_text()),
            "queue": pd.read_csv(ROOT / "results/member_a_annotation_review_queue.csv", dtype=str, keep_default_na=False),
            "summary": pd.read_csv(ROOT / "results/member_a_dataset_summary.csv")}


def test_member_a_files_untouched(outputs):
    assert outputs["before"] == outputs["after"]


def test_composition_matches_reported(outputs):
    c = outputs["audit"]["composition"]
    assert (c["target_posts"], c["replies_quotes"]) == (24, 240)
    assert (c["positive_targets"], c["positive_replies"]) == (4, 16)
    assert c["independent_conversations"] == 24


def test_structure_clean(outputs):
    s = outputs["audit"]["structure"]
    assert s["duplicate_urls"] == 0 and s["duplicate_rows"] == 0
    assert s["parent_text_mismatches"] == [] and s["invalid_label_values"] == []
    assert outputs["audit"]["consistency_rule_violations"] == []


def test_all_metric_checks_pass(outputs):
    v = outputs["verif"]
    assert v["all_checks_passed"], [(k, c) for k, x in v["versions"].items() for c in x.get("checks", []) if not c["ok"]]
    assert "NOT reproduced" in v["scope_note"]          # never claims model reproduction
    assert "DEVELOPMENT-SET" in v["evaluation_status"]   # never presented as generalization
    assert v["current_version"] == "v4_nli"


def _scoped(v, key):
    di = v["versions"][key]["denominator_issue"]
    t, r = di["potential-pile-on_scoped_to_24_targets"], di["pile-on-reply_scoped_to_240_replies"]
    return (t["tp"], t["fp"], t["fn"], t["tn"]), (r["tp"], r["fp"], r["fn"], r["tn"])


def test_scoped_matrices_every_version(outputs):
    v = outputs["verif"]
    assert _scoped(v, "v3") == ((3, 0, 1, 20), (4, 3, 12, 221))
    if "denominator_issue" in v["versions"].get("v4_nli", {}):
        assert _scoped(v, "v4_nli") == ((4, 0, 0, 20), (10, 0, 6, 224))
        assert _scoped(v, "v4_llm") == ((4, 0, 0, 20), (14, 0, 2, 224))


def test_version_sources_not_mixed(outputs):
    vs = outputs["verif"]["versions"]
    assert vs["v3"]["source"].endswith("metrics.json") and "results" not in vs["v3"]["source"]
    if "source" in vs.get("v4_nli", {}):
        assert vs["v4_nli"]["source"] == "pileon-labeler/results/metrics.json"
        assert "llm" in vs["v4_llm"]["source"]


def test_live_run_flagged_as_not_v4(outputs):
    live = outputs["verif"]["live_cost_run"]
    if live and live.get("status") != "not provided":
        assert live["rows_covered"] == 40 and live["consistent_with_v4_replay"] is False


def test_queue_contains_all_positives_and_borderline(outputs):
    q, d = outputs["queue"], pd.read_csv(REAL_DATA, dtype=str, keep_default_na=False)
    assert set(d[d.Labels != "[]"].URL) <= set(q.url)
    assert set(d[d.notes.str.contains("BORDERLINE")].URL) <= set(q.url)
    assert (q[q.url.isin(d[d.Labels != "[]"].URL)].priority == "1").all()
    assert (q.priority == "3").sum() > 0                  # representative negatives included


def test_queue_has_blank_reviewer_columns(outputs):
    q = outputs["queue"]
    for c in ("reviewer1_decision", "reviewer2_decision", "final_adjudicated_decision"):
        assert (q[c] == "").all(), "reviewer decisions must never be pre-filled"


def test_queue_original_labels_preserved(outputs):
    q, d = outputs["queue"], pd.read_csv(REAL_DATA, dtype=str, keep_default_na=False)
    m = q.merge(d, left_on="url", right_on="URL")
    assert (m.original_label == m.Labels).all()


def test_thread_summary(outputs):
    s = outputs["summary"]
    assert len(s) == 24 and s.n_replies_sampled.eq(10).all()
    assert s.n_positive_replies.sum() == 16


def test_figures_written(outputs):
    for f in ("label_performance", "confusion_matrices", "errors_by_case_type", "class_balance"):
        assert (ROOT / "results" / "figures" / f"member_a_{f}.png").stat().st_size > 10_000
