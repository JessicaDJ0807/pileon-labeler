"""
Compare independent LLM annotations of the review items (model-vs-model agreement).

    python evaluation/compare_model_annotations.py <dir with out_<model>.json files>

Each out_<model>.json was produced BLIND: the model saw only the rubric and the post text (no draft labels, notes,
suggestions or model results). Outputs in results/review/:
  real_model_agreement.json / .csv     per-item votes (real data: PRIVATE, gitignored via real_*)
  synthetic_model_agreement.json / .csv
  docs/model_annotation_agreement.md    aggregate numbers only (no post text)

IMPORTANT: agreement between models from one vendor is NOT inter-annotator agreement between people. Models share
training and can share blind spots. Use disagreement to find hard items, never agreement as proof of correctness.
"""
from __future__ import annotations

import itertools
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from merge_reviews import VALID, norm, original_labels  # noqa: E402
from metrics import cohen_kappa  # noqa: E402

OUT = ROOT / "results" / "review"
MAIN = {"real": "decision", "synthetic": "pile_on"}


def fleiss_kappa(table: list[list[str]]) -> float | None:
    """table[i] = the labels all raters gave item i (same number of raters per item)."""
    if not table:
        return None
    n = len(table[0])
    cats = sorted({c for row in table for c in row})
    N = len(table)
    counts = [[row.count(c) for c in cats] for row in table]
    p_j = [sum(r[j] for r in counts) / (N * n) for j in range(len(cats))]
    P_i = [(sum(x * x for x in r) - n) / (n * (n - 1)) for r in counts]
    P_bar, P_e = sum(P_i) / N, sum(p * p for p in p_j)
    if P_e == 1:
        return 1.0
    return round((P_bar - P_e) / (1 - P_e), 4)


def load(dir_: Path):
    models = {}
    for f in sorted(dir_.glob("out_*.json")):
        name = f.stem[4:]
        d = json.loads(f.read_text())
        models[name] = d
    if not models:
        raise SystemExit(f"no out_<model>.json files in {dir_}")
    return models


def analyse(kind: str, models: dict, ids: list[str], extra: dict) -> tuple[dict, pd.DataFrame]:
    col = MAIN[kind]
    allowed = VALID[kind][col]
    votes, problems = {}, []
    for m, d in models.items():
        part = d.get(kind, {})
        for i in ids:
            v = norm((part.get(i) or {}).get(col, ""))
            if v not in allowed:
                problems.append(f"{m}:{i}={v!r}")
            votes.setdefault(i, {})[m] = v
    names = list(models)
    orig = original_labels(kind, ids)
    rows = []
    for i in ids:
        vs = [votes[i][m] for m in names]
        c = Counter(vs)
        top, k = c.most_common(1)[0]
        level = "unanimous" if k == len(vs) else ("majority" if k > len(vs) / 2 else "split")
        row = {"item_id": i, **{f"model_{m}": votes[i][m] for m in names},
               "majority": top if level != "split" else "", "agreement": level, "n_distinct": len(c),
               "original_draft": orig[i]}
        for ename, edict in extra.items():
            row[ename] = norm((edict.get(i) or {}).get(col, ""))
        rows.append(row)
    df = pd.DataFrame(rows)

    def groups():
        if kind == "real":
            return {"target posts": [i for i in ids if "-T" in i], "replies/quotes": [i for i in ids if "-T" not in i]}
        return {"scenarios": ids}

    res = {"kind": kind, "models": names, "blind": True, "invalid_values": problems,
           "note": "LLM-vs-LLM agreement (one vendor). Not inter-annotator agreement between people.", "by_group": {}}
    for g, gids in groups().items():
        sub = df[df.item_id.isin(gids)]
        table = [[r[f"model_{m}"] for m in names] for r in sub.to_dict("records")]
        binary = [["pos" if x in ("potential-pile-on", "pile-on-reply", "yes") else "not" for x in row] for row in table]
        res["by_group"][g] = {
            "n": len(gids),
            "fleiss_kappa": fleiss_kappa(table) if len(names) > 2 else None,
            "fleiss_kappa_binary_positive": fleiss_kappa(binary) if len(names) > 2 else None,
            "agreement_levels": sub.agreement.value_counts().to_dict(),
            "pairwise_cohen_kappa": {f"{a} vs {b}": cohen_kappa(list(sub[f"model_{a}"]), list(sub[f"model_{b}"]))
                                     for a, b in itertools.combinations(names, 2)},
            "each_model_vs_draft_raw": {m: round(float((sub[f"model_{m}"] == sub.original_draft).mean()), 4) for m in names},
            "majority_vs_draft_raw": round(float((sub.majority == sub.original_draft)[sub.majority != ""].mean()), 4)
            if (sub.majority != "").any() else None,
            "positives_per_model": {m: int(sub[f"model_{m}"].isin(["potential-pile-on", "pile-on-reply", "yes"]).sum())
                                    for m in names},
            "positives_in_draft": int(sub.original_draft.isin(["potential-pile-on", "pile-on-reply", "yes"]).sum()),
        }
        for ename in extra:
            res["by_group"][g][f"majority_vs_{ename}_raw"] = (
                round(float((sub.majority == sub[ename])[sub.majority != ""].mean()), 4) if (sub.majority != "").any() else None)
    res["items_not_unanimous"] = df[df.agreement != "unanimous"].item_id.tolist()
    res["items_majority_differs_from_draft"] = df[(df.majority != "") & (df.majority != df.original_draft)].item_id.tolist()
    return res, df


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    models = load(Path(sys.argv[1]))
    summary = {}
    for kind in ("real", "synthetic"):
        sheet = OUT / f"{kind}_reviewer1.csv"
        if not sheet.exists():
            continue
        ids = sorted(pd.read_csv(sheet, dtype=str).item_id)
        extra = {}
        sug = OUT / f"{kind}_ai_suggestions.json"
        if sug.exists():   # Claude Opus pre-annotation in the main session: NOT blind (saw drafts/notes)
            extra["main_session_suggestion_nonblind"] = json.loads(sug.read_text())["items"]
        res, df = analyse(kind, models, ids, extra)
        (OUT / f"{kind}_model_agreement.json").write_text(json.dumps(res, indent=2))
        df.to_csv(OUT / f"{kind}_model_agreement.csv", index=False)
        summary[kind] = res
        print(kind, json.dumps({g: {k: v[k] for k in ("n", "fleiss_kappa", "fleiss_kappa_binary_positive", "agreement_levels")}
                                for g, v in res["by_group"].items()}), "invalid:", res["invalid_values"][:5])
    write_doc(summary)


def write_doc(summary: dict):
    L = ["# Model-vs-model annotation agreement (aggregate)", "",
         "Several Claude models annotated the review items **blind**: rubric + post text only, with no draft labels, notes, "
         "suggestions or model results. **This is LLM agreement from one vendor, not inter-annotator agreement between people.** "
         "Models can share blind spots, so agreement is weak evidence of correctness; disagreement is a strong signal that an "
         "item is hard. Per-item votes for the real data are private (`results/review/real_model_agreement.csv`).", ""]
    for kind, res in summary.items():
        L.append(f"## {'Real data (59 items)' if kind == 'real' else 'Synthetic held-out (16 scenarios)'}")
        L.append(f"Models: {', '.join(res['models'])}")
        L.append("")
        L.append("| Group | n | Fleiss κ (all labels) | Fleiss κ (positive vs not) | unanimous / majority / split | majority = draft |")
        L.append("|---|---|---|---|---|---|")
        for g, v in res["by_group"].items():
            lv = v["agreement_levels"]
            mvd = "" if v["majority_vs_draft_raw"] is None else f"{v['majority_vs_draft_raw']:.0%}"
            L.append(f"| {g} | {v['n']} | {v['fleiss_kappa']} | {v['fleiss_kappa_binary_positive']} | "
                     f"{lv.get('unanimous', 0)} / {lv.get('majority', 0)} / {lv.get('split', 0)} | {mvd} |")
        L.append("")
        L.append(f"- Items not unanimous: {len(res['items_not_unanimous'])}. Items where the model majority differs from the "
                 f"original draft: {len(res['items_majority_differs_from_draft'])}.")
        L.append("")
    (ROOT / "docs" / "model_annotation_agreement.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
