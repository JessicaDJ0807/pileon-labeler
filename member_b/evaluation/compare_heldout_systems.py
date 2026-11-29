"""
Compare Member A's v4 labeler with Member B's frozen baselines on the SAME eligible held-out scenarios.
Reads the per-scenario prediction CSVs written by evaluate.py / run_member_a_v4.py (no re-running,
no tuning). Uncertain-gold scenarios are excluded and counted. `review` is reported both as an
abstention (excluded) and as a negative (strict: no label was applied).

    python evaluation/compare_heldout_systems.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from metrics import wilson  # noqa: E402

M = ROOT / "results" / "metrics"
OUT = ROOT / "results" / "member_a_v4"
FIG = ROOT / "results" / "figures"
SYSTEMS = [
    ("A_v4_nli", "Member A v4 (local NLI, real labeler)"),
    ("B_volume", "Baseline: volume"),
    ("B_volume_authors", "Baseline: distinct authors"),
    ("B_hostile_lexicon", "Baseline: hostile lexicon"),
    ("discovery_ref", "A2 discovery.py prototype"),
]


def score(df: pd.DataFrame, review_as: str) -> dict:
    d = df[df.gold.isin(["pile_on", "not_pile_on"])].copy()
    n_review = int((d.pred == "review").sum())
    if review_as == "exclude":
        d = d[d.pred != "review"]
    else:
        d.loc[d.pred == "review", "pred"] = "not_pile_on"
    pos, neg = d.gold == "pile_on", d.gold == "not_pile_on"
    tp = int((pos & (d.pred == "pile_on")).sum()); fn = int((pos & (d.pred != "pile_on")).sum())
    fp = int((neg & (d.pred == "pile_on")).sum()); tn = int((neg & (d.pred != "pile_on")).sum())
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    return {"n": len(d), "review_predictions": n_review, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p and r else None,
            "fpr": fp / (fp + tn) if fp + tn else None,
            "recall_ci95": wilson(tp, tp + fn) if tp + fn else None,
            "fpr_ci95": wilson(fp, fp + tn) if fp + tn else None}


REVIEWED = "--reviewed" in sys.argv     # gold from the human-reviewed labels (results/review/)
SUFFIX = "_reviewed" if REVIEWED else ""


def regold(df: pd.DataFrame) -> pd.DataFrame:
    if not REVIEWED:
        return df
    lab = pd.read_csv(ROOT / "results" / "review" / "scenario_labels_reviewed.csv", dtype=str, keep_default_na=False)
    gold = {r.scenario_id: {"Yes": "pile_on", "No": "not_pile_on"}.get(r.pile_on, "uncertain") for r in lab.itertuples()}
    return df.assign(gold=df.scenario_id.map(gold))


def main():
    frames, out = {}, {"split": "heldout", "labels": "human-reviewed" if REVIEWED else "original", "systems": {}}
    for key, name in SYSTEMS:
        f = M / f"{key}_heldout_predictions.csv"
        if not f.exists():
            out["systems"][key] = {"name": name, "status": "not run"}
            continue
        df = regold(pd.read_csv(f, dtype=str, keep_default_na=False))
        frames[key] = df
        out["systems"][key] = {"name": name, "strict_review_as_negative": score(df, "negative"),
                               "review_excluded": score(df, "exclude")}
    any_df = next(iter(frames.values()))
    out["n_scenarios"] = len(any_df)
    out["n_uncertain_excluded"] = int((~any_df.gold.isin(["pile_on", "not_pile_on"])).sum())
    out["uncertain_excluded_ids"] = sorted(any_df[~any_df.gold.isin(["pile_on", "not_pile_on"])].scenario_id)
    out["v4_claude"] = ("not run: Claude stage 2 needs cached answers for these scenarios (none exist) or paid "
                        "API calls (not authorized)")
    (OUT / f"heldout_comparison{SUFFIX}.json").write_text(json.dumps(out, indent=2, default=str))

    # per-scenario outcome grid
    eligible = any_df[any_df.gold.isin(["pile_on", "not_pile_on"])].sort_values(["gold", "scenario_id"],
                                                                                ascending=[False, True])
    grid = pd.DataFrame({key: frames[key].set_index("scenario_id").loc[eligible.scenario_id, "pred"]
                         for key in frames})
    gold = eligible.set_index("scenario_id").gold
    lines = ["| Scenario | Gold | n interactions | " + " | ".join(k for k in grid.columns) + " |",
             "|---|---|---|" + "---|" * len(grid.columns)]
    ninter = eligible.set_index("scenario_id").n_interactions
    for sid in grid.index:
        cells = []
        for k in grid.columns:
            p = grid.loc[sid, k]
            o = ("REVIEW" if p == "review" else
                 "TP" if gold[sid] == p == "pile_on" else "TN" if gold[sid] == p == "not_pile_on" else
                 "FN" if gold[sid] == "pile_on" else "FP")
            cells.append(o)
        lines.append(f"| {sid} | {gold[sid]} | {ninter[sid]} | " + " | ".join(cells) + " |")
    (OUT / f"heldout_per_scenario{SUFFIX}.md").write_text("\n".join(lines) + "\n")
    plot(grid, gold, ninter)
    for key, v in out["systems"].items():
        s = v.get("strict_review_as_negative")
        if s:
            print(f"{key:<20} n={s['n']} TP={s['tp']} FP={s['fp']} FN={s['fn']} TN={s['tn']} "
                  f"R={s['recall']} FPR={s['fpr']} review={s['review_predictions']}")


def plot(grid, gold, ninter):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ok, bad, rev, ink = "#257de0", "#f47230", "#c9ced6", "#1f2328"
    labels = {"A_v4_nli": "Member A v4\n(real labeler)", "B_volume": "Volume\nbaseline",
              "B_volume_authors": "Distinct-author\nbaseline", "B_hostile_lexicon": "Hostile-lexicon\nbaseline",
              "discovery_ref": "A2 prototype\n(discovery.py)"}
    fig, ax = plt.subplots(figsize=(9.5, 6.4))
    for j, k in enumerate(grid.columns):
        for i, sid in enumerate(grid.index):
            p = grid.loc[sid, k]
            o = ("REV" if p == "review" else
                 "TP" if gold[sid] == p == "pile_on" else "TN" if gold[sid] == p == "not_pile_on" else
                 "FN" if gold[sid] == "pile_on" else "FP")
            color = rev if o == "REV" else ok if o in ("TP", "TN") else bad
            ax.add_patch(plt.Rectangle((j + 0.04, i + 0.06), 0.92, 0.88, color=color, lw=0))
            ax.text(j + 0.5, i + 0.5, o, ha="center", va="center", fontsize=9, color="white" if o != "REV" else ink,
                    fontweight="bold")
    ax.set_xlim(0, len(grid.columns)); ax.set_ylim(len(grid.index), 0)
    ax.set_xticks([j + 0.5 for j in range(len(grid.columns))])
    ax.set_xticklabels([labels.get(k, k) for k in grid.columns], fontsize=8.5)
    ax.xaxis.tick_top()
    ax.set_yticks([i + 0.5 for i in range(len(grid.index))])
    ax.set_yticklabels([f"{sid}  {'pile-on' if gold[sid] == 'pile_on' else 'not'}  ({ninter[sid]} int.)"
                        for sid in grid.index], fontsize=8.5)
    n_pos = int((gold == "pile_on").sum())
    ax.axhline(n_pos, color=ink, lw=1.2)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=ok, label="correct (TP/TN)"), Patch(color=bad, label="error (FN/FP)"),
                       Patch(color=rev, label="routed to review (no label)")],
              loc="upper center", bbox_to_anchor=(0.45, -0.02), ncol=3, frameon=False, fontsize=8.5)
    n_unc = 16 - len(grid.index)
    fig.suptitle(f"Independent synthetic held-out set: per-scenario outcome ({len(grid.index)} decided scenarios; "
                 f"{n_unc} Uncertain excluded)", fontsize=10, y=0.995)
    fig.text(0.5, -0.03, ("Labels human-reviewed by one reviewer (AI-suggested, then confirmed or changed). " if REVIEWED else
                          "Synthetic labels written with AI assistance (not human-reviewed). ")
             + "Baselines tuned on dev only; Member A v4 run with its default thresholds, unmodified.",
             ha="center", fontsize=7.5, color="#57606a")
    fig.tight_layout()
    fig.savefig(FIG / f"heldout_v4_vs_baselines{SUFFIX}.png", dpi=170, bbox_inches="tight")


if __name__ == "__main__":
    main()
