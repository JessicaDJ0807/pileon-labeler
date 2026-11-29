"""
Merge two independent reviewer sheets, measure agreement, and (after adjudication) write corrected labels.

  1. Both reviewers fill their sheet from make_reviewer_sheets.py, independently.
  2. python evaluation/merge_reviews.py merge real results/review/real_reviewer1.csv results/review/real_reviewer2.csv \
         --names "Name One" "Name Two"
     -> results/review/real_agreement.json, real_agreement.md (text for ANNOTATION.md), real_adjudication.csv
  3. A third member fills `final_decision` (+ `adjudicator`, `explanation`) for every row marked DISAGREE.
     Rows where the reviewers agreed are pre-filled with their shared decision (the agreement rule).
  4. python evaluation/merge_reviews.py finalize real results/review/real_adjudication.csv
     -> results/review/data_reviewed.csv (a NEW file; the original data.csv is never edited)

Use `synthetic` instead of `real` for the synthetic sheets (-> scenario_labels_reviewed.csv).

ONE reviewer only:  python evaluation/merge_reviews.py single real results/review/real_reviewer1.csv --name "Name"
  The reviewer's decisions are final; reports agreement with the AI-assisted draft (not inter-annotator
  agreement) and writes the corrected-label file in one step.
Nothing is filled in for a reviewer: blank or invalid cells are reported and the merge stops.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from metrics import cohen_kappa  # noqa: E402
from member_a_paths import REAL_DATA  # noqa: E402

OUT = ROOT / "results" / "review"
VALID = {
    "real": {"decision": {"potential-pile-on", "pile-on-reply", "none", "uncertain"},
             "in_scope": {"yes", "no", "unsure"}},
    "synthetic": {"pile_on": {"yes", "no", "uncertain"},
                  "recommended_action": {"label", "review", "no_label"},
                  "in_scope": {"yes", "no", "unsure"}},
}
MAIN = {"real": "decision", "synthetic": "pile_on"}
ALIASES = {"[]": "none", "no label": "none", "no-label": "none", "nolabel": "no_label", "no label ": "none",
           "pile_on": "potential-pile-on", "pile-on": "potential-pile-on", "reply": "pile-on-reply",
           "y": "yes", "n": "no", "u": "uncertain"}


def norm(v: str) -> str:
    v = str(v).strip().lower()
    return ALIASES.get(v, v)


def load_sheet(path: Path, kind: str) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    for col, allowed in VALID[kind].items():
        if col not in df.columns:
            raise SystemExit(f"{path.name}: missing column '{col}' (is this a {kind} sheet?)")
        df[col] = df[col].map(norm)
    problems = []
    for col, allowed in VALID[kind].items():
        bad = df[~df[col].isin(allowed)]
        for r in bad.itertuples():
            problems.append(f"{r.item_id}: {col} = '{getattr(r, col)}'" + (" (blank)" if getattr(r, col) == "" else ""))
    if problems:
        raise SystemExit(f"{path.name}: {len(problems)} blank or invalid cells, fix them first "
                         f"(allowed: {json.dumps({k: sorted(v) for k, v in VALID[kind].items()})}):\n  "
                         + "\n  ".join(problems[:40]))
    return df.set_index("item_id")


def original_labels(kind: str, ids) -> dict:
    """The label being checked: Member A's AI-assisted draft (real) or the designer label (synthetic)."""
    if kind == "real":
        from audit_member_a_data import load
        d = load().set_index("example_id")
        lab = d.loc[list(ids), "Labels"]
        return {i: {'["potential-pile-on"]': "potential-pile-on", '["pile-on-reply"]': "pile-on-reply"}.get(v, "none")
                for i, v in lab.items()}
    s = pd.read_csv(ROOT / "scenario_labels.csv", dtype=str, keep_default_na=False).set_index("scenario_id")
    return {i: s.loc[i, "pile_on"].lower() for i in ids}


def agreement(a: list, b: list) -> dict:
    n = len(a)
    return {"n": n, "raw_agreement": round(sum(x == y for x, y in zip(a, b)) / n, 4) if n else None,
            "cohen_kappa": cohen_kappa(a, b) if n else None,
            "pairs": {f"{x} | {y}": c for (x, y), c in sorted(Counter(zip(a, b)).items())}}


def positive(kind, v):
    return v in ({"potential-pile-on", "pile-on-reply"} if kind == "real" else {"yes"})


def merge(kind: str, p1: Path, p2: Path, names: list[str], out_dir: Path = OUT):
    r1, r2 = load_sheet(p1, kind), load_sheet(p2, kind)
    if set(r1.index) != set(r2.index):
        raise SystemExit(f"the two sheets hold different items: only in 1: {sorted(set(r1.index) - set(r2.index))[:5]}, "
                         f"only in 2: {sorted(set(r2.index) - set(r1.index))[:5]}")
    ids = sorted(r1.index)
    col = MAIN[kind]
    orig = original_labels(kind, ids)
    groups = {"all": ids}
    if kind == "real":
        groups = {"target posts": [i for i in ids if r1.loc[i, "role"] == "TARGET"],
                  "replies/quotes": [i for i in ids if r1.loc[i, "role"] != "TARGET"]}
    res = {"kind": kind, "merged_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "reviewers": names, "n_items": len(ids), "by_group": {}}
    for g, gids in groups.items():
        a, b = [r1.loc[i, col] for i in gids], [r2.loc[i, col] for i in gids]
        res["by_group"][g] = {
            "between_reviewers": agreement(a, b),
            "between_reviewers_binary_positive": agreement([str(positive(kind, x)) for x in a],
                                                           [str(positive(kind, x)) for x in b]),
            "reviewer1_vs_original": agreement(a, [orig[i] for i in gids]),
            "reviewer2_vs_original": agreement(b, [orig[i] for i in gids]),
            "uncertain": {"reviewer1": sum(x == "uncertain" for x in a), "reviewer2": sum(x == "uncertain" for x in b)},
        }
    if "in_scope" in r1.columns:
        res["in_scope_between_reviewers"] = agreement([r1.loc[i, "in_scope"] for i in ids], [r2.loc[i, "in_scope"] for i in ids])
    res["n_disagreements"] = int(sum(r1.loc[i, col] != r2.loc[i, col] for i in ids))
    sel = OUT / f"{kind}_selection.json"
    if kind == "real" and sel.exists():
        res["selection"] = json.loads(sel.read_text())

    # adjudication sheet: agreed rows pre-filled by the agreement rule, disagreements left blank
    keep = [c for c in ("thread", "role", "url", "replying_to_text", "text", "card") if c in r1.columns]
    adj = r1[keep].copy().loc[ids]
    adj["original_label"] = [orig[i] for i in ids]
    for k, r in (("reviewer1", r1), ("reviewer2", r2)):
        adj[f"{k}_{col}"] = [r.loc[i, col] for i in ids]
        adj[f"{k}_note"] = [r.loc[i, "note"] for i in ids]
        if kind == "synthetic":
            adj[f"{k}_recommended_action"] = [r.loc[i, "recommended_action"] for i in ids]
    adj["status"] = ["AGREE" if r1.loc[i, col] == r2.loc[i, col] else "DISAGREE" for i in ids]
    adj["final_decision"] = [r1.loc[i, col] if r1.loc[i, col] == r2.loc[i, col] else "" for i in ids]
    if kind == "synthetic":
        adj["final_recommended_action"] = [r1.loc[i, "recommended_action"]
                                           if r1.loc[i, "recommended_action"] == r2.loc[i, "recommended_action"]
                                           and r1.loc[i, col] == r2.loc[i, col] else "" for i in ids]
    adj["adjudicator"] = ""
    adj["explanation"] = ""
    adj = adj.reset_index().rename(columns={"index": "item_id"})
    adj = adj.sort_values("status", ascending=False, kind="stable")      # DISAGREE rows first

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{kind}_agreement.json").write_text(json.dumps(res, indent=2))
    adj.to_csv(out_dir / f"{kind}_adjudication.csv", index=False)
    (out_dir / f"{kind}_agreement.md").write_text(annotation_text(kind, res))
    print(json.dumps({g: {"kappa": v["between_reviewers"]["cohen_kappa"],
                          "raw": v["between_reviewers"]["raw_agreement"], "n": v["between_reviewers"]["n"]}
                      for g, v in res["by_group"].items()}, indent=1))
    print(f"{res['n_disagreements']} disagreements -> {out_dir / f'{kind}_adjudication.csv'} "
          f"(fill final_decision, adjudicator, explanation on DISAGREE rows)")


def check_consistency(r: pd.DataFrame, kind: str):
    """A reply can only be a pile-on reply inside a thread whose target is a pile-on (rubric)."""
    if kind != "real":
        return
    target = r[r.role == "TARGET"].set_index("thread").decision
    bad = r[(r.role != "TARGET") & (r.decision == "pile-on-reply") & (r.thread.map(target) != "potential-pile-on")]
    if len(bad):
        raise SystemExit("inconsistent: pile-on-reply under a thread whose target is not potential-pile-on: "
                         + ", ".join(f"{i} (thread {t} = {target.get(t)})" for i, t in zip(bad.index, bad.thread))
                         + ". Change the target or these replies, then rerun.")


def single(kind: str, path: Path, name: str, out_dir: Path = OUT):
    """One human reviewer: their decision is final. Reports agreement with the original (AI-assisted) draft,
    which is NOT inter-annotator agreement, and writes the corrected labels directly."""
    r = load_sheet(path, kind)
    check_consistency(r, kind)
    ids = sorted(r.index)
    col = MAIN[kind]
    orig = original_labels(kind, ids)
    groups = {"all": ids}
    if kind == "real":
        groups = {"target posts": [i for i in ids if r.loc[i, "role"] == "TARGET"],
                  "replies/quotes": [i for i in ids if r.loc[i, "role"] != "TARGET"]}
    res = {"kind": kind, "mode": "single_reviewer", "merged_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "reviewers": [name] if name else [], "n_items": len(ids),
           "note": "One reviewer: no inter-annotator agreement exists. 'reviewer_vs_draft' compares the human "
                   "decision with the original AI-assisted label; it is not a reliability measure.",
           "by_group": {}}
    for g, gids in groups.items():
        a_, o_ = [r.loc[i, col] for i in gids], [orig[i] for i in gids]
        res["by_group"][g] = {"reviewer_vs_draft": agreement(a_, o_),
                              "reviewer_vs_draft_binary_positive": agreement([str(positive(kind, x)) for x in a_],
                                                                             [str(positive(kind, x)) for x in o_]),
                              "uncertain": sum(x == "uncertain" for x in a_)}
    sel = OUT / f"{kind}_selection.json"
    if kind == "real" and sel.exists():
        res["selection"] = json.loads(sel.read_text())
    keep = [c for c in ("thread", "role", "url", "replying_to_text", "text", "card") if c in r.columns]
    adj = r[keep].copy().loc[ids]
    adj["original_label"] = [orig[i] for i in ids]
    adj["reviewer_decision"] = [r.loc[i, col] for i in ids]
    adj["reviewer_note"] = [r.loc[i, "note"] for i in ids]
    adj["status"] = "SINGLE"
    adj["final_decision"] = adj.reviewer_decision
    if kind == "synthetic":
        adj["final_recommended_action"] = [r.loc[i, "recommended_action"] for i in ids]
    adj["adjudicator"] = name
    adj["explanation"] = adj.reviewer_note
    adj = adj.reset_index().rename(columns={"index": "item_id"})
    res["n_changed_from_draft"] = int((adj.final_decision != adj.original_label).sum())
    if "ai_suggested" in r.columns:     # AI pre-annotation mode: report how often the human overrode it
        sug = r.loc[ids, "ai_suggested"].map(norm)
        res["ai_preannotation"] = {"n_with_suggestion": int((sug != "").sum()),
                                   "n_decision_differs_from_suggestion": int(((sug != "") & (sug != r.loc[ids, col])).sum()),
                                   "n_any_field_changed": int((r.loc[ids, "kept_ai_suggestion"] == "no").sum())}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{kind}_agreement.json").write_text(json.dumps(res, indent=2))
    adj.to_csv(out_dir / f"{kind}_adjudication.csv", index=False)
    (out_dir / f"{kind}_agreement.md").write_text(annotation_text(kind, res))
    finalize(kind, out_dir / f"{kind}_adjudication.csv", out_dir)
    print(json.dumps({g: {"raw_vs_draft": v["reviewer_vs_draft"]["raw_agreement"],
                          "kappa_vs_draft": v["reviewer_vs_draft"]["cohen_kappa"], "n": v["reviewer_vs_draft"]["n"]}
                      for g, v in res["by_group"].items()}, indent=1))


def annotation_text(kind: str, res: dict) -> str:
    """Draft wording for ANNOTATION.md §3 / the report: computed numbers only, names as given."""
    if res.get("mode") == "single_reviewer":
        who = res["reviewers"][0] if res["reviewers"] else "[reviewer name]"
        draft = "AI-assisted draft label" if kind == "real" else "AI-assisted draft label (synthetic scenarios were written with AI assistance)"
        lines = [f"### Human review ({'real data' if kind == 'real' else 'synthetic held-out'}), {res['merged_at'][:10]}",
                 f"- One reviewer ({who}) checked every item without seeing the draft labels or model predictions; "
                 "the reviewer's decision is final. No second reviewer was available, so no inter-annotator "
                 "agreement (Cohen's κ between people) can be reported.",
                 f"- Items reviewed: {res['n_items']}" + (f" ({res['selection']['selection']}); "
                                                         f"{res['selection']['not_reviewed']} were NOT re-reviewed."
                                                         if res.get("selection") else ".")]
        for g, v in res["by_group"].items():
            b_ = v["reviewer_vs_draft"]
            lines.append(f"- {g}: the reviewer agreed with the {draft} on {b_['raw_agreement']:.0%} of items "
                         f"(κ vs. draft = {b_['cohen_kappa']}, n = {b_['n']}); {v['uncertain']} marked uncertain.")
        if res.get("ai_preannotation"):
            ap = res["ai_preannotation"]
            lines[1] = (f"- Procedure: an AI pass (Claude) pre-annotated every item with a short reason; one reviewer ({who}) "
                        "checked each item and confirmed or changed it, and the reviewer's decision is final. No second "
                        "reviewer was available, so no inter-annotator agreement can be reported.")
            lines.append(f"- The reviewer changed the AI suggestion's decision on {ap['n_decision_differs_from_suggestion']} "
                         f"of {ap['n_with_suggestion']} items (any field on {ap['n_any_field_changed']}).")
        lines.append(f"- Labels changed from the draft: {res['n_changed_from_draft']} (see the finalize output).")
        lines.append("- Limitation: single-reviewer labels can carry one person's judgment; agreement with the "
                     "AI draft is not a reliability measure." + (" Labels were confirmed from AI suggestions, so they "
                     "are not independent of AI judgment (anchoring risk), which matters especially when scoring the "
                     "Claude-based classifier." if res.get("ai_preannotation") else ""))
        return "\n".join(lines) + "\n"
    who = " and ".join(res["reviewers"]) if res["reviewers"] else "[reviewer names]"
    lines = [f"### Human review ({'real data' if kind == 'real' else 'synthetic held-out'}), merged {res['merged_at'][:10]}",
             f"- Reviewers: {who}, independently, without seeing the drafted labels or model predictions.",
             f"- Items reviewed: {res['n_items']}" + (f" ({res['selection']['selection']}); "
                                                     f"{res['selection']['not_reviewed']} were NOT re-reviewed."
                                                     if res.get("selection") else ".")]
    for g, v in res["by_group"].items():
        b = v["between_reviewers"]
        lines.append(f"- {g}: raw agreement {b['raw_agreement']:.0%}, Cohen's κ = {b['cohen_kappa']} (n = {b['n']}); "
                     f"agreement with the {'AI-assisted draft' if kind == 'real' else 'designer label'}: "
                     f"{v['reviewer1_vs_original']['raw_agreement']:.0%} / {v['reviewer2_vs_original']['raw_agreement']:.0%}.")
    lines.append(f"- Disagreements: {res['n_disagreements']}, resolved by [adjudicator name] "
                 "(fill in after `merge_reviews.py finalize`; unresolved rows become `uncertain`).")
    lines.append("- Labels changed from the original: [from finalize output].")
    return "\n".join(lines) + "\n"


def finalize(kind: str, adj_path: Path, out_dir: Path = OUT):
    adj = pd.read_csv(adj_path, dtype=str, keep_default_na=False)
    col = MAIN[kind]
    adj["final_decision"] = adj.final_decision.map(norm)
    missing = adj[adj.final_decision == ""]
    if len(missing):
        raise SystemExit(f"{len(missing)} rows still have no final_decision: {missing.item_id.tolist()[:10]}")
    bad = adj[~adj.final_decision.isin(VALID[kind][col])]
    if len(bad):
        raise SystemExit(f"invalid final_decision values: {bad[['item_id', 'final_decision']].values.tolist()[:10]}")
    undocumented = adj[(adj.status == "DISAGREE") & ((adj.adjudicator == "") | (adj.explanation == ""))]
    if len(undocumented):
        raise SystemExit(f"{len(undocumented)} adjudicated rows lack adjudicator/explanation: "
                         f"{undocumented.item_id.tolist()[:10]}")
    final = dict(zip(adj.item_id, adj.final_decision))
    changed = {i: (o, final[i]) for i, o in zip(adj.item_id, adj.original_label) if o != final[i]}
    if kind == "real":
        from audit_member_a_data import load
        d = load()
        raw = pd.read_csv(REAL_DATA, dtype=str, keep_default_na=False)
        to_json = {"potential-pile-on": '["potential-pile-on"]', "pile-on-reply": '["pile-on-reply"]',
                   "none": "[]", "uncertain": ""}        # empty Labels = not scored by test_policy_labeler.py
        raw["original_label"] = raw["Labels"]
        raw["human_reviewed"] = d.example_id.isin(final).values
        raw["Labels"] = [to_json[final[e]] if e in final else lab for e, lab in zip(d.example_id, raw.Labels)]
        raw["changed"] = raw.Labels != raw.original_label
        out = out_dir / "data_reviewed.csv"
        raw.to_csv(out, index=False)
    else:
        s = pd.read_csv(ROOT / "scenario_labels.csv", dtype=str, keep_default_na=False)
        s["original_pile_on"] = s.pile_on
        s["human_reviewed"] = s.scenario_id.isin(final)
        s["pile_on"] = [final[i].capitalize() if i in final else p for i, p in zip(s.scenario_id, s.pile_on)]
        if "final_recommended_action" in adj.columns:
            act = {i: a for i, a in zip(adj.item_id, adj.final_recommended_action.map(norm)) if a}
            s["recommended_action"] = [act.get(i, a) for i, a in zip(s.scenario_id, s.recommended_action)]
        s.loc[s.human_reviewed, "review_status"] = "human_adjudicated"
        s["changed"] = s.pile_on != s.original_pile_on
        out = out_dir / "scenario_labels_reviewed.csv"
        s.to_csv(out, index=False)
    summary = {"finalized_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "n_reviewed": len(final), "n_adjudicated": int((adj.status == "DISAGREE").sum()),
               "n_changed_from_original": len(changed), "changes": changed, "output": out.name}
    (out_dir / f"{kind}_finalize.json").write_text(json.dumps(summary, indent=2))
    print(f"wrote {out} ({len(final)} reviewed, {len(changed)} changed from the original). "
          f"Original label files are untouched.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("merge"); m.add_argument("kind", choices=["real", "synthetic"])
    m.add_argument("sheet1", type=Path); m.add_argument("sheet2", type=Path)
    m.add_argument("--names", nargs=2, default=[], metavar=("REVIEWER1", "REVIEWER2"))
    sg = sub.add_parser("single", help="one reviewer: their decisions are final")
    sg.add_argument("kind", choices=["real", "synthetic"]); sg.add_argument("sheet", type=Path)
    sg.add_argument("--name", default="")
    f = sub.add_parser("finalize"); f.add_argument("kind", choices=["real", "synthetic"])
    f.add_argument("adjudication", type=Path)
    for p in (m, f, sg):
        p.add_argument("--out", type=Path, default=OUT, help="output folder (default results/review/)")
    a = ap.parse_args()
    if a.cmd == "merge":
        merge(a.kind, a.sheet1, a.sheet2, a.names, a.out)
    elif a.cmd == "single":
        single(a.kind, a.sheet, a.name, a.out)
    else:
        finalize(a.kind, a.adjudication, a.out)


if __name__ == "__main__":
    main()
