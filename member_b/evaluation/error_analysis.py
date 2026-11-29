"""
Error analysis for evaluated runs: false positives / false negatives with suggested causes,
error breakdown by scenario category, and behaviour on uncertain ground truth.

  python evaluation/error_analysis.py                    # all non-mock runs found in results/metrics/
  python evaluation/error_analysis.py --run discovery_ref --split heldout

Suggested causes are RULE-BASED from the scenario's tags/category (see CAUSE_RULES). They are a
starting point for the team's manual analysis, not a diagnosis. Confirm each one by reading the
scenario and the predictor's reasons.
Outputs: results/error_analysis/<run>_<split>.md, results/figures/errors_by_category_<split>.png
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from schema import load_csv  # noqa: E402

METRICS = ROOT / "results" / "metrics"
OUT = ROOT / "results" / "error_analysis"
FIG = ROOT / "results" / "figures"

CATEGORY_NAMES = {
    "C01": "multi-account attack", "C02": "legit criticism", "C03": "high-volume benign",
    "C04": "single-account", "C05": "mixed crit.+attack", "C06": "satire/sarcasm",
    "C07": "third-party target", "C08": "cross-thread (quote/mention)", "C09": "low-toxicity cumulative",
    "C10": "viral controversy"}

# (outcome, tag or category or bucket, cause). The first match wins, in this order.
CAUSE_RULES = [
    ("FP", "tag:third_party", "failure to identify the target (abuse aimed at someone else)"),
    ("FP", "tag:satire", "failure to recognize sarcasm/satire or context"),
    ("FP", "tag:toxic_words_benign", "misclassification of hostility (harsh words, non-personal or affectionate)"),
    ("FP", "tag:sarcasm", "failure to recognize sarcasm or context"),
    ("FP", "tag:single_author_multi", "counted one actor as a crowd (distinct-author signal missing)"),
    ("FP", "tag:copy_paste", "benign coordination (copy-paste campaign) read as a swarm"),
    ("FP", "bucket:high_volume_benign", "overreliance on volume, or lexical misfire on benign text (check)"),
    ("FP", "tag:high_volume_disagreement", "overreliance on volume (legitimate disagreement)"),
    ("FP", "bucket:legit_criticism", "legitimate criticism treated as personal attack"),
    ("FP", "tag:mixed", "threshold sensitivity (a few attackers among critics)"),
    ("FN", "tag:missing_context", "missing original-post context"),
    ("FN", "tag:context_dependent", "failure to identify the target (target is not the root author / needs context)"),
    ("FN", "tag:third_person_about_target", "failure to identify the target (third-person reference to the poster)"),
    ("FN", "tag:emoji_only", "misclassification of hostility (low-toxicity / emoji dunks)"),
    ("FN", "tag:obfuscation", "misclassification of hostility (obfuscated spelling)"),
    ("FN", "tag:non_english", "misclassification of hostility (non-English)"),
    ("FN", "tag:slow_burn", "inadequate observation window (spread over days)"),
    ("FN", "tag:missing_timestamp", "missing behavioral information (timestamps)"),
    ("FN", "tag:missing_author", "missing behavioral information (authors)"),
    ("FN", "tag:low_volume_hostile", "threshold sensitivity (small but hostile cluster)"),
    ("FN", "tag:mention", "cross-channel abuse (mentions/quotes) under-weighted"),
    ("FN", "tag:quote", "cross-channel abuse (mentions/quotes) under-weighted"),
    ("FN", "tag:copy_paste", "misclassification of hostility (no 'you'/insult in copy-paste text)"),
]


def suggest_cause(row) -> str:
    outcome = "FP" if row.outcome.startswith("FP") else "FN"
    if "missing" in row.outcome:
        return "no prediction produced (crash/timeout/None)"
    tags = set(str(row.stress_tags).split(";"))
    for out, key, cause in CAUSE_RULES:
        if out != outcome:
            continue
        kind, val = key.split(":", 1)
        if (kind == "tag" and val in tags) or (kind == "bucket" and row.bucket == val) or \
           (kind == "category" and row.category == val):
            return cause
    return "threshold sensitivity" if outcome == "FN" else "hostility/volume signal over-triggered"


def analyze(run: str, split: str) -> dict | None:
    pred_path = METRICS / f"{run}_{split}_predictions.csv"
    meta_path = METRICS / f"{run}_{split}.json"
    if not pred_path.exists():
        return None
    per = load_csv(pred_path)
    meta = json.loads(meta_path.read_text())
    posts = load_csv(ROOT / "data.csv")
    errs = per[per.outcome.str.startswith(("FP", "FN"))].copy()
    errs["suggested_cause"] = errs.apply(suggest_cause, axis=1)
    m = meta["scenario_level"]["metrics"]
    L = [f"# Error analysis: {run} ({split})", ""]
    if meta.get("is_mock"):
        L += ["> ⚠ **MOCK predictor: pipeline check only, no real signal. Do not report.**", ""]
    L += [f"Predictor: {meta['predictor']}  ", f"Ground truth provenance: {meta['ground_truth_provenance']}  ",
          f"Scenario-level: n={m['n']}, TP={m['tp']}, FP={m['fp']}, TN={m['tn']}, FN={m['fn']}, "
          f"precision={m['precision']}, recall={m['recall']}, F1={m['f1']}", "",
          "Suggested causes are rule-based from scenario tags; **confirm manually**.", ""]
    cause_counts = errs.groupby(["outcome", "suggested_cause"]).size().reset_index(name="n")
    if len(cause_counts):
        L += ["## Error causes (suggested)", "", "| Outcome | Suggested cause | n |", "|---|---|---|"]
        L += [f"| {r.outcome} | {r.suggested_cause} | {r.n} |" for r in cause_counts.itertuples()]
        L.append("")
    for kind, title in (("FP", "False positives (labeled a pile-on, ground truth says not)"),
                        ("FN", "False negatives (missed pile-ons)")):
        sub = errs[errs.outcome.str.startswith(kind)]
        L += [f"## {title}: {len(sub)}", ""]
        for r in sub.itertuples():
            sample = posts[(posts.scenario_id == r.scenario_id) & (posts.interaction_type != "root")].text.head(3)
            L += [f"### {r.scenario_id} · {r.category} {CATEGORY_NAMES.get(r.category, '')} · {r.bucket}",
                  f"- Prediction: `{r.pred}` (score {r.score or 'n/a'}); gold `{r.gold}`",
                  f"- Size: {r.n_interactions} interactions, {r.n_distinct_interactors} distinct accounts; tags: {r.stress_tags or '-'}",
                  f"- Annotation rationale: {r.rationale}",
                  f"- Suggested cause: **{r.suggested_cause}**",
                  "- Sample interactions: " + " / ".join(f"“{t[:70]}”" for t in sample), ""]
    unc = per[per.outcome == "uncertain_gt"]
    if len(unc):
        L += ["## Behaviour on ground-truth-Uncertain scenarios (ideal: `review`)", "",
              "| Scenario | Category | Prediction |", "|---|---|---|"]
        L += [f"| {r.scenario_id} | {r.category} | {r.pred} |" for r in unc.itertuples()]
        L.append("")
    ab = per[per.outcome == "abstain_excluded"]
    if len(ab):
        L += [f"## Abstentions (`review`) on decided scenarios: {len(ab)}", "",
              ", ".join(f"{r.scenario_id} (gold {r.gold})" for r in ab.itertuples()), ""]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{run}_{split}.md").write_text("\n".join(L))
    errs.to_csv(OUT / f"{run}_{split}_errors.csv", index=False)
    return {"run": run, "split": split, "is_mock": meta.get("is_mock"), "errors": errs, "per": per}


def plot_errors_by_category(analyses: list[dict], split: str):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rs = [a for a in analyses if a["split"] == split and not a["is_mock"]]
    if not rs:
        return
    cats = sorted(CATEGORY_NAMES)
    fig, ax = plt.subplots(figsize=(8, 3.8), dpi=150)
    w = 0.8 / len(rs)
    palette = ["#2a78d6", "#1baf7a", "#eba01f", "#d6455a", "#7a5af8", "#6b7280"]
    for k, a in enumerate(rs):
        e = a["errors"]
        vals = [int((e.category == c).sum()) for c in cats]
        ax.bar([i + (k - (len(rs) - 1) / 2) * w for i in range(len(cats))], vals, width=w,
               label=a["run"], color=palette[k % len(palette)])
    ax.set_xticks(range(len(cats)), [f"{c} {CATEGORY_NAMES[c]}" for c in cats], fontsize=6,
                  rotation=30, ha="right")
    ax.set_ylabel("# errors (FP+FN)")
    ax.set_title(f"Scenario-level errors by guideline category, {split} split", fontsize=8)
    ax.legend(fontsize=6, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    ax.yaxis.get_major_locator().set_params(integer=True)
    fig.tight_layout()
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / f"errors_by_category_{split}.png")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run")
    ap.add_argument("--split", default=None, choices=["dev", "heldout", "all"])
    args = ap.parse_args()
    runs = sorted({p.name.rsplit("_", 2)[0] for p in METRICS.glob("*_predictions.csv")})
    runs = [args.run] if args.run else runs
    splits = [args.split] if args.split else ["dev", "heldout"]
    analyses = [a for r in runs for s in splits if (a := analyze(r, s))]
    for s in splits:
        plot_errors_by_category(analyses, s)
    for a in analyses:
        e = a["errors"]
        print(f"{a['run']:22s} {a['split']:8s} FP={int(e.outcome.str.startswith('FP').sum())} "
              f"FN={int(e.outcome.str.startswith('FN').sum())}{'  (MOCK)' if a['is_mock'] else ''}")
    print(f"wrote {OUT.relative_to(ROOT)}/ and results/figures/errors_by_category_*.png")


if __name__ == "__main__":
    main()
