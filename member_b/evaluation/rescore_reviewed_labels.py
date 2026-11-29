"""
Re-score Member A's real-data results and the synthetic held-out comparison with the HUMAN-REVIEWED labels.

    python evaluation/rescore_reviewed_labels.py

Real data: Member A's predictions.csv is not available, so each changed row's prediction is DEDUCED from the
version's per-case-type counts: a case type with 0 false positives means every draft-negative row in it was
predicted negative; 0 false negatives means every draft-positive row was predicted positive. A changed row whose
prediction cannot be deduced is reported as a range (best / worst case). Reviewed `uncertain` rows are excluded.
Synthetic held-out: scenario predictions are known exactly (results/metrics/*_heldout_predictions.csv).

Output: results/review/rescored_with_reviewed_labels.json (counts only, no post text).
"""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from member_a_paths import A_ROOT, V3_METRICS  # noqa: E402
from metrics import wilson  # noqa: E402

REVIEW = ROOT / "results" / "review"
VERSIONS = {"v3": V3_METRICS, "v4_nli": A_ROOT / "results" / "metrics.json",
            "v4_llm": A_ROOT / "results" / "llm" / "metrics_llm.json"}
POS = {"potential-pile-on", "pile-on-reply"}


def rates(c):
    tp, fp, fn = c["tp"], c["fp"], c["fn"]
    return {**c, "precision": round(tp / (tp + fp), 4) if tp + fp else None,
            "recall": round(tp / (tp + fn), 4) if tp + fn else None,
            "recall_ci95": wilson(tp, tp + fn) if tp + fn else None}


def real_rescore():
    from audit_member_a_data import load
    d = load().set_index("example_id")
    fin = json.loads((REVIEW / "real_finalize.json").read_text())
    changes = fin["changes"]                                    # id -> [old, new]
    out = {"n_reviewed": fin["n_reviewed"], "changed_rows": changes, "versions": {}}
    ver = json.loads((ROOT / "results" / "member_a_metrics_verification.json").read_text())["versions"]
    for v, path in VERSIONS.items():
        m = json.loads(Path(path).read_text())["per_case_type"]
        di = ver[v]["denominator_issue"]
        base = {"target": {k: di["potential-pile-on_scoped_to_24_targets"][k] for k in ("tp", "fp", "fn", "tn")},
                "reply": {k: di["pile-on-reply_scoped_to_240_replies"][k] for k in ("tp", "fp", "fn", "tn")}}
        known, unknown = {}, []
        for i, (old, new) in changes.items():
            e = m[d.loc[i, "case_type"]]
            if old not in POS and e["false_positives"] == 0:
                known[i] = False
            elif old in POS and e["false_negatives"] == 0:
                known[i] = True
            elif old in POS and e["false_negatives"] == e["n"]:
                known[i] = False
            else:
                unknown.append(i)
        scenarios = []
        for combo in itertools.product([False, True], repeat=len(unknown)):
            pred = {**known, **dict(zip(unknown, combo))}
            c = {g: dict(base[g]) for g in base}
            for i, (old, new) in changes.items():
                g = "target" if d.loc[i, "role"] == "target" else "reply"
                p = pred[i]
                # remove the row's old outcome
                c[g][("tp" if p else "fn") if old in POS else ("fp" if p else "tn")] -= 1
                if new == "uncertain":
                    continue                                    # excluded from scoring
                c[g][("tp" if p else "fn") if new in POS else ("fp" if p else "tn")] += 1
            scenarios.append({"assumed_predictions_for_unknown_rows": dict(zip(unknown, combo)),
                              "target": rates(c["target"]), "reply": rates(c["reply"])})
        out["versions"][v] = {"draft_labels": {g: rates(base[g]) for g in base},
                              "deduced_predictions": known, "undeducible_rows": unknown,
                              "reviewed_labels": scenarios}
    return out


def heldout_rescore():
    lab = pd.read_csv(REVIEW / "scenario_labels_reviewed.csv", dtype=str, keep_default_na=False)
    gold = {r.scenario_id: {"Yes": "pile_on", "No": "not_pile_on"}.get(r.pile_on, "uncertain")
            for r in lab[lab.split == "heldout"].itertuples()}
    out = {"n_scenarios": len(gold), "uncertain_excluded": sorted(k for k, g in gold.items() if g == "uncertain"),
           "systems": {}}
    for key in ("A_v4_nli", "B_volume", "B_volume_authors", "B_hostile_lexicon", "discovery_ref"):
        f = ROOT / "results" / "metrics" / f"{key}_heldout_predictions.csv"
        if not f.exists():
            continue
        p = pd.read_csv(f, dtype=str, keep_default_na=False).set_index("scenario_id").pred
        c = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
        for sid, g in gold.items():
            if g == "uncertain":
                continue
            pos = p.get(sid) == "pile_on"                       # review / no label = negative (strict)
            c[("tp" if pos else "fn") if g == "pile_on" else ("fp" if pos else "tn")] += 1
        c = rates(c)
        c["fpr"] = round(c["fp"] / (c["fp"] + c["tn"]), 4) if c["fp"] + c["tn"] else None
        out["systems"][key] = c
    return out


def plot(real: dict):
    """Precision/recall per label and version with the reviewed labels. Where the value depends on an
    undeducible prediction, the solid bar is the lower value and the light segment extends to the upper one."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    VCOL = {"v3": "#b3b3b3", "v4_nli": "#257de0", "v4_llm": "#f47230"}
    VSHORT = {"v3": "v3 (historical)", "v4_nli": "v4 local NLI (default)", "v4_llm": "v4 Claude (opt-in, cached)"}
    INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.7), dpi=170, sharey=True)
    for ax, (g, title) in zip(axes, [("target", "potential-pile-on (24 target posts; 5 positive, 1 uncertain)"),
                                     ("reply", "pile-on-reply (240 replies; 17 positive, 3 uncertain)")]):
        vs = list(real["versions"])
        w = 0.26
        for k, v in enumerate(vs):
            scen = [s_[g] for s_ in real["versions"][v]["reviewed_labels"]]
            for i, met in enumerate(("precision", "recall")):
                x = i + (k - (len(vs) - 1) / 2) * w
                vals = [c[met] for c in scen if c[met] is not None]
                if not vals:
                    continue
                lo, hi = min(vals), max(vals)
                ax.bar(x, lo, width=w - 0.03, color=VCOL[v], label=VSHORT[v] if (i == 0 and g == "target") else None)
                if hi > lo:
                    ax.bar(x, hi - lo, bottom=lo, width=w - 0.03, color=VCOL[v], alpha=0.35)
                cis = []
                for c in scen:
                    n = c["tp"] + (c["fp"] if met == "precision" else c["fn"])
                    if n:
                        cis.append(wilson(c["tp"], n))
                if cis:
                    cl, ch = min(ci[0] for ci in cis), max(ci[1] for ci in cis)
                    ax.errorbar(x, hi, yerr=[[hi - cl], [ch - hi]], fmt="none", ecolor=INK2, lw=0.8, capsize=2)
                fr = sorted({f"{c['tp']}/{c['tp'] + (c['fp'] if met == 'precision' else c['fn'])}" for c in scen},
                            key=lambda f_: int(f_.split("/")[0]) / int(f_.split("/")[1]), reverse=True)   # top = upper value
                ax.text(x, (max(ci[1] for ci in cis) if cis else hi) + 0.025, "\n".join(fr) if len(fr) > 1 else fr[0],
                        ha="center", va="bottom", fontsize=5.6, color=INK)
        ax.set_xticks([0, 1], ["precision", "recall"], fontsize=7.5, color=INK)
        ax.set_ylim(0, 1.25)
        ax.set_yticks([0, .25, .5, .75, 1])
        ax.set_title(title, fontsize=7.2, color=INK)
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color(INK2)
        ax.tick_params(colors=INK2, labelsize=7)
        ax.yaxis.grid(True, color=GRID, lw=0.6)
        ax.set_axisbelow(True)
    fig.legend(fontsize=7, frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, -0.01))
    fig.suptitle("Member A labeler on its development set, scored with HUMAN-REVIEWED labels (same data used for tuning)\n"
                 "light segment = range where one row's prediction can't be deduced without predictions.csv; "
                 "whiskers = Wilson 95% CI", fontsize=7.2, color=INK, x=0.02, ha="left")
    fig.tight_layout(rect=(0, 0.07, 1, 0.92))
    fig.savefig(ROOT / "results" / "figures" / "member_a_label_performance_reviewed.png")
    plt.close(fig)


def main():
    res = {"note": "Labels: human-reviewed (one reviewer, AI pre-annotation). Real-data predictions deduced from "
                   "per-case-type counts; ranges where a row's prediction cannot be deduced.",
           "real": real_rescore(), "synthetic_heldout": heldout_rescore()}
    (REVIEW / "rescored_with_reviewed_labels.json").write_text(json.dumps(res, indent=2, default=str))
    plot(res["real"])
    for v, r in res["real"]["versions"].items():
        print(v, "unknown:", r["undeducible_rows"])
        for s in r["reviewed_labels"]:
            t, rp = s["target"], s["reply"]
            print(f"   assume {s['assumed_predictions_for_unknown_rows']}: target {t['tp']}/{t['tp']+t['fn']} "
                  f"(FP {t['fp']}), reply {rp['tp']}/{rp['tp']+rp['fn']} (FP {rp['fp']}, P={rp['precision']})")
    for k, c in res["synthetic_heldout"]["systems"].items():
        print(f"heldout {k:<18} TP {c['tp']} FP {c['fp']} FN {c['fn']} TN {c['tn']}")
    print("heldout uncertain excluded:", res["synthetic_heldout"]["uncertain_excluded"])


if __name__ == "__main__":
    main()
