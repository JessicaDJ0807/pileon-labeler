"""
Tests for the reviewer-sheet and merge tools. All reviewer decisions below are TEST FIXTURES written to a
temporary folder, never to results/review/.

    python -m pytest evaluation/test_review_tools.py -q
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
import merge_reviews as M  # noqa: E402
from make_reviewer_sheets import synthetic_sheet  # noqa: E402

LEAKS = {"original_label", "case_type", "priority", "review_reason", "original_notes", "Labels", "notes",
         "bucket", "category", "rationale", "split"}


def fill(sheet: pd.DataFrame, pile_on: dict) -> pd.DataFrame:
    s = sheet.copy()
    s["pile_on"] = s.item_id.map(pile_on)
    s["recommended_action"] = s.pile_on.map({"Yes": "label", "No": "no_label", "Uncertain": "review"})
    s["in_scope"] = "yes"
    s["note"] = "test fixture"
    return s


@pytest.fixture()
def sheets(tmp_path):
    base = synthetic_sheet(False, 1)
    ids = sorted(base.item_id)
    r1 = {i: "Yes" if k % 2 else "No" for k, i in enumerate(ids)}
    r2 = dict(r1)
    r2[ids[0]] = "Uncertain"; r2[ids[1]] = "No" if r1[ids[1]] == "Yes" else "Yes"   # two planted disagreements
    p1, p2 = tmp_path / "s1.csv", tmp_path / "s2.csv"
    fill(base, r1).to_csv(p1, index=False)
    fill(synthetic_sheet(False, 2), r2).to_csv(p2, index=False)
    return tmp_path, p1, p2, ids


def test_synthetic_sheet_is_blind():
    sh = synthetic_sheet(False, 1)
    assert not (set(sh.columns) & LEAKS)
    assert len(sh) == 16 and (sh[["pile_on", "recommended_action", "in_scope", "note"]] == "").all().all()
    assert list(sh.item_id) != list(synthetic_sheet(False, 2).item_id)       # different order per reviewer


def test_real_sheets_are_blind_if_present():
    f = ROOT / "results" / "review" / "real_reviewer1.csv"
    if not f.exists():
        pytest.skip("real sheets not generated (private data)")
    sh = pd.read_csv(f, dtype=str, keep_default_na=False)
    assert not (set(sh.columns) & LEAKS)
    assert (sh[["decision", "in_scope", "note"]] == "").all().all(), "real reviewer sheet must start blank"


def test_merge_counts_and_kappa(sheets):
    out, p1, p2, ids = sheets
    M.merge("synthetic", p1, p2, ["A", "B"], out)
    res = json.loads((out / "synthetic_agreement.json").read_text())
    assert res["n_items"] == 16 and res["n_disagreements"] == 2
    b = res["by_group"]["all"]["between_reviewers"]
    assert b["raw_agreement"] == round(14 / 16, 4) and b["cohen_kappa"] is not None
    adj = pd.read_csv(out / "synthetic_adjudication.csv", dtype=str, keep_default_na=False)
    assert (adj[adj.status == "DISAGREE"].final_decision == "").all()      # never decided for the adjudicator
    assert (adj[adj.status == "AGREE"].final_decision != "").all()


def test_blank_cells_stop_the_merge(sheets, tmp_path):
    out, p1, p2, ids = sheets
    s = pd.read_csv(p1, dtype=str, keep_default_na=False)
    s.loc[0, "pile_on"] = ""
    s.to_csv(p1, index=False)
    with pytest.raises(SystemExit):
        M.merge("synthetic", p1, p2, [], out)


def test_finalize_requires_adjudication_then_writes_new_file(sheets):
    out, p1, p2, ids = sheets
    M.merge("synthetic", p1, p2, [], out)
    adj_path = out / "synthetic_adjudication.csv"
    with pytest.raises(SystemExit):                                         # disagreements unresolved
        M.finalize("synthetic", adj_path, out)
    adj = pd.read_csv(adj_path, dtype=str, keep_default_na=False)
    dis = adj.status == "DISAGREE"
    adj.loc[dis, "final_decision"] = "uncertain"
    adj.loc[dis, "final_recommended_action"] = "review"
    adj.loc[dis, "adjudicator"] = "C"
    adj.loc[dis, "explanation"] = "test fixture"
    adj.to_csv(adj_path, index=False)
    before = (ROOT / "scenario_labels.csv").read_bytes()
    M.finalize("synthetic", adj_path, out)
    assert (ROOT / "scenario_labels.csv").read_bytes() == before            # original never edited
    s = pd.read_csv(out / "scenario_labels_reviewed.csv", dtype=str, keep_default_na=False)
    assert s.human_reviewed.eq("True").sum() == 16


def test_single_reviewer_mode(sheets):
    out, p1, p2, ids = sheets
    M.single("synthetic", p1, "Solo", out)
    res = json.loads((out / "synthetic_agreement.json").read_text())
    assert res["mode"] == "single_reviewer" and "between_reviewers" not in res["by_group"]["all"]
    text = (out / "synthetic_agreement.md").read_text()
    assert "no inter-annotator" in text.lower() and "not a reliability measure" in text
    s = pd.read_csv(out / "scenario_labels_reviewed.csv", dtype=str, keep_default_na=False)
    assert s.human_reviewed.eq("True").sum() == 16
