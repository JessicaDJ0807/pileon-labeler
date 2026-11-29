"""
Mathematical verification of Member A's reported metrics for every version against the reported
TP/FP/FN/TN counts and the labeled data (`member A/data.csv`, identical to `pileon-labeler/data.csv`):
  v3      member A/metrics.json                          (historical, first hand-off)
  v4_nli  pileon-labeler/results/metrics.json            (current default)
  v4_llm  pileon-labeler/results/llm/metrics_llm.json    (opt-in Claude stage 2)
plus the live-cost run (pileon-labeler/results/live_cost/metrics.json).

  python evaluation/verify_member_a_metrics.py

IMPORTANT: this checks ARITHMETIC and INTERNAL CONSISTENCY only. Member A's real-data fixtures and
prediction file are not available, so no real-data prediction is reproduced here. All three versions
are DEVELOPMENT-SET numbers (tuned on the same 24 conversations).
"Verified" below means "the reported numbers follow from the reported counts", not "the model
was re-run".

Outputs: results/member_a_metrics_verification.json, results/figures/member_a_*.png
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from metrics import wilson  # noqa: E402

from member_a_paths import A_ROOT, REAL_DATA, V3_METRICS, display  # noqa: E402

DATA = REAL_DATA
OUT = ROOT / "results"
FIG = OUT / "figures"
TOL = 6e-4                       # reported values are rounded to 4 decimals
# validated categorical palette (dataviz reference, light mode); contrast WARN -> values are labeled
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def rates(tp, fp, fn, tn) -> dict:
    """Recompute every rate from raw counts (None when the denominator is 0)."""
    r = lambda a, b: a / b if b else None  # noqa: E731
    p, rec = r(tp, tp + fp), r(tp, tp + fn)
    spec = r(tn, tn + fp)
    return {"n": tp + fp + fn + tn, "precision": p, "recall": rec,
            "f1": (2 * p * rec / (p + rec)) if p and rec else (0.0 if p is not None and rec is not None else None),
            "false_positive_rate": r(fp, fp + tn), "false_negative_rate": r(fn, fn + tp),
            "accuracy": r(tp + tn, tp + fp + fn + tn), "specificity": spec,
            "balanced_accuracy": (rec + spec) / 2 if rec is not None and spec is not None else None,
            "ci95_precision": wilson(tp, tp + fp), "ci95_recall": wilson(tp, tp + fn),
            "ci95_false_positive_rate": wilson(fp, fp + tn)}


def check_block(name: str, block: dict, checks: list) -> dict:
    rec = rates(block["tp"], block["fp"], block["fn"], block["tn"])
    for k in ("precision", "recall", "f1", "false_positive_rate", "accuracy"):
        if k in block:
            if block[k] is None:   # Member A reports undefined (e.g. F1 with TP = 0) as null
                ok = rec[k] in (None, 0.0) and block["tp"] == 0 if k == "f1" else rec[k] is None
            else:
                ok = rec[k] is not None and abs(rec[k] - block[k]) <= TOL
            checks.append({"check": f"{name}.{k} recomputed from counts", "reported": block[k],
                           "recomputed": round(rec[k], 4) if rec[k] is not None else None, "ok": ok})
    return rec


def r4(d: dict) -> dict:
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in d.items()}


VERSIONS = {
    # key: (label, metrics file, what it is)
    "v3": ("v3 (first hand-off, historical)", V3_METRICS,
           "earlier iteration; replay mode; local NLI"),
    "v4_nli": ("v4 local NLI (current default)", A_ROOT / "results" / "metrics.json",
               "pileon-labeler commit 2519c39; replay mode; local NLI + rules"),
    "v4_llm": ("v4 Claude stage 2 (opt-in)", A_ROOT / "results" / "llm" / "metrics_llm.json",
               "pileon-labeler commit 2519c39; replay mode; Claude answers served from an unshared cache"),
}
CURRENT = "v4_nli"


def verify_version(key: str, m: dict, d: pd.DataFrame) -> dict:
    checks: list[dict] = []
    add = lambda c, ok, **kw: checks.append({"check": c, "ok": bool(ok), **kw})  # noqa: E731

    # 1. arithmetic of every reported block
    any_rec = check_block("any_label", m["any_label"], checks)
    tgt_rep = check_block("potential-pile-on", m["per_label"]["potential-pile-on"], checks)
    rep_rep = check_block("pile-on-reply", m["per_label"]["pile-on-reply"], checks)
    add("exact_match_accuracy == any_label.accuracy (single-label rows)", abs(m["exact_match_accuracy"] - m["any_label"]["accuracy"]) <= TOL)

    # 2. counts vs data.csv
    n_rows, n_t, n_r = len(d), int((d.role == "target").sum()), int((d.role != "target").sum())
    pos_t = int((d.Labels == '["potential-pile-on"]').sum())
    pos_r = int((d.Labels == '["pile-on-reply"]').sum())
    pl = m["per_label"]
    add("n_scored == rows in data.csv", m["n_scored"] == n_rows, reported=m["n_scored"], data=n_rows)
    for name, blk in [("any_label", m["any_label"])] + list(pl.items()):
        add(f"{name}: tp+fp+fn+tn == n_scored", sum(blk[k] for k in ("tp", "fp", "fn", "tn")) == n_rows)
    add("potential-pile-on: tp+fn == positive targets in data", pl["potential-pile-on"]["tp"] + pl["potential-pile-on"]["fn"] == pos_t, data=pos_t)
    add("pile-on-reply: tp+fn == positive replies in data", pl["pile-on-reply"]["tp"] + pl["pile-on-reply"]["fn"] == pos_r, data=pos_r)
    for k in ("tp", "fp", "fn"):
        add(f"any_label.{k} == sum over labels", m["any_label"][k] == sum(pl[l][k] for l in pl))

    # 3. per-case-type consistency
    pct = m["per_case_type"]
    data_ct = d.case_type.value_counts().to_dict()
    add("per_case_type n matches data.csv for every case type", all(pct[c]["n"] == data_ct.get(c) for c in pct)
        and set(pct) == set(data_ct), mismatches={c: (pct[c]["n"], data_ct.get(c)) for c in pct if pct[c]["n"] != data_ct.get(c)})
    add("sum per_case_type FP == any_label.fp", sum(v["false_positives"] for v in pct.values()) == m["any_label"]["fp"])
    add("sum per_case_type FN == any_label.fn", sum(v["false_negatives"] for v in pct.values()) == m["any_label"]["fn"])
    bad_acc = {c: v for c, v in pct.items()
               if abs((v["n"] - v["false_positives"] - v["false_negatives"]) / v["n"] - v["exact_match_accuracy"]) > TOL}
    add("per_case_type exact_match_accuracy == (n - FP - FN)/n", not bad_acc, mismatches=list(bad_acc))
    reply_cts = set(d[d.role != "target"].case_type)
    fp_cts = {c for c, v in pct.items() if v["false_positives"]}
    add("all FPs fall in reply case types (so target rows are TN for the reply label)", fp_cts <= reply_cts, fp_case_types=sorted(fp_cts))
    target_fn = sum(v["false_negatives"] for c, v in pct.items() if c not in reply_cts)
    add("target-row FNs (non-reply case types) == potential-pile-on FN", target_fn == pl["potential-pile-on"]["fn"])

    # 4. scope-corrected confusion matrices (denominator issue)
    t_scoped = {"tp": pl["potential-pile-on"]["tp"], "fp": pl["potential-pile-on"]["fp"],
                "fn": pl["potential-pile-on"]["fn"], "tn": pl["potential-pile-on"]["tn"] - n_r}
    r_scoped = {"tp": pl["pile-on-reply"]["tp"], "fp": pl["pile-on-reply"]["fp"],
                "fn": pl["pile-on-reply"]["fn"], "tn": pl["pile-on-reply"]["tn"] - n_t}
    add("scoped target matrix sums to 24 targets", sum(t_scoped.values()) == n_t)
    add("scoped reply matrix sums to 240 replies", sum(r_scoped.values()) == n_r)

    # 5. cascade: reply labels require a labeled parent (confirmed in v4 code: decide_participant)
    pos_threads = d[(d.role == "target") & d.pos].thread_id.tolist()
    per_thread_pos = {int(t): int(d[(d.thread_id == t) & (d.role != "target")].pos.sum()) for t in pos_threads}
    if t_scoped["fn"]:
        scen = []
        for missed, k in per_thread_pos.items():
            in_detected_pos = pos_r - k
            in_detected_neg = (len(pos_threads) - t_scoped["fn"]) * 10 - in_detected_pos
            scen.append({"missed_thread": missed, "positive_replies_lost_by_cascade": k,
                         "reply_FN_within_detected_threads": pl["pile-on-reply"]["fn"] - k,
                         "reply_recall_within_detected_threads": round(pl["pile-on-reply"]["tp"] / in_detected_pos, 4),
                         "reply_FPR_within_detected_threads": round(pl["pile-on-reply"]["fp"] / in_detected_neg, 4)})
        cascade = {"note": "one positive target missed; which one is not in metrics.json, so all possibilities are listed",
                   "positive_replies_per_positive_thread": per_thread_pos, "scenarios": scen,
                   "cascade_FN_range": [min(per_thread_pos.values()), max(per_thread_pos.values())]}
    else:
        neg_in_pos_threads = len(pos_threads) * 10 - pos_r
        cascade = {"note": "no positive target missed: no reply FN is inherited from the thread decision; every "
                           "reply FN is a directedness / per-reply-rule miss",
                   "positive_replies_per_positive_thread": per_thread_pos, "cascade_FN_range": [0, 0],
                   "reply_FPR_within_the_4_pile_on_threads": {"fp": r_scoped["fp"], "negatives": neg_in_pos_threads,
                                                              "rate": round(r_scoped["fp"] / neg_in_pos_threads, 4)}}

    t_rec, r_rec = rates(**t_scoped), rates(**r_scoped)
    return {
        "all_checks_passed": all(ch["ok"] for ch in checks),
        "checks": checks,
        "reported_vs_recomputed": {"any_label": r4(any_rec), "potential-pile-on (reported scope: all 264 rows)": r4(tgt_rep),
                                   "pile-on-reply (reported scope: all 264 rows)": r4(rep_rep)},
        "denominator_issue": {
            "finding": "per_label TN counts include rows that can never carry that label (target label: all 240 replies; "
                       "reply label: all 24 targets). The scoped matrices use only eligible rows.",
            "potential-pile-on_scoped_to_24_targets": {**t_scoped, **r4(t_rec)},
            "pile-on-reply_scoped_to_240_replies": {**r_scoped, **r4(r_rec)},
        },
        "overall_any_label": {k: m["any_label"][k] for k in ("tp", "fp", "fn", "tn")} | r4(rates(**{k: m["any_label"][k] for k in ("tp", "fp", "fn", "tn")})),
        "cascade_analysis": cascade,
        "accuracy_is_misleading": {
            "majority_class_baseline_accuracy_all_rows": round((n_rows - pos_t - pos_r) / n_rows, 4),
            "reported_exact_match_accuracy": m["exact_match_accuracy"],
        },
        "per_case_type_errors": {k: v for k, v in pct.items() if v["false_positives"] or v["false_negatives"]},
        "cost_reported": m.get("cost"),
        "thresholds": m.get("thresholds"),
    }


def verify_live(d: pd.DataFrame, v4: dict) -> dict:
    path = A_ROOT / "results" / "live_cost" / "metrics.json"
    if not path.exists():
        return {"status": "not provided"}
    m = json.loads(path.read_text())
    checks = []
    for name, blk in [("any_label", m["any_label"])] + list(m["per_label"].items()):
        check_block(f"live.{name}", blk, checks)
    first = d.head(m["n_scored"])
    comp_ok = first.case_type.value_counts().to_dict() == {k: v["n"] for k, v in m["per_case_type"].items()}
    checks.append({"check": "live per_case_type n == first n_scored rows of data.csv", "ok": comp_ok})
    v4_fp = v4["overall_any_label"]["fp"]
    return {
        "file": "pileon-labeler/results/live_cost/metrics.json",
        "all_checks_passed": all(c["ok"] for c in checks), "checks": checks,
        "rows_covered": m["n_scored"], "rows_are_first_n_of_data_csv": comp_ok,
        "positives_covered": {"targets": int(((first.role == "target") & first.pos).sum()),
                              "replies": int(((first.role != "target") & first.pos).sum())},
        "live_detection": {"target": {k: m["per_label"]["potential-pile-on"][k] for k in ("tp", "fp", "fn")},
                           "reply": {k: m["per_label"]["pile-on-reply"][k] for k in ("tp", "fp", "fn")}},
        "consistent_with_v4_replay": False if m["any_label"]["fp"] > v4_fp else None,
        "inconsistency": (f"live run has {m['any_label']['fp']} FP and pile-on-reply 0/4 on these rows; v4 replay has "
                          f"{v4_fp} FP over ALL 264 rows. The live run therefore did not run the current v4 code on the "
                          "same data (older code or changed live posts). Its cost figures must not be reported as v4 costs."),
        "cost": m["cost"],
    }


def main():
    d = pd.read_csv(DATA, dtype=str, keep_default_na=False)
    d["thread_id"] = (d.role == "target").cumsum()
    d["pos"] = d.Labels != "[]"
    a_data = A_ROOT / "data.csv"
    same_data = a_data.exists() and a_data.read_bytes() == DATA.read_bytes()

    versions = {}
    for key, (label, path, what) in VERSIONS.items():
        if not path.exists():
            versions[key] = {"label": label, "status": f"missing: {display(path)}"}
            continue
        versions[key] = {"label": label, "source": display(path), "what": what,
                         **verify_version(key, json.loads(path.read_text()), d)}
    live = verify_live(d, versions[CURRENT]) if "overall_any_label" in versions.get(CURRENT, {}) else {}
    llm_cost = (versions.get("v4_llm", {}).get("cost_reported") or {})
    report = {
        "scope_note": ("Mathematical verification only: every number is recomputed from the reported counts and "
                       "checked against data.csv. Predictions on the real data were NOT reproduced: Member A's real-data "
                       "fixtures/ and predictions.csv are not available (gitignored, shared separately)."),
        "dataset": "same 264 rows / 24 conversations for all versions" if same_data else "WARNING: data.csv copies differ",
        "evaluation_status": ("DEVELOPMENT-SET results: thresholds and v4 rules were chosen on these same 24 conversations. "
                              "Not evidence of generalization. Independent held-out results: results/member_a_v4/."),
        "current_version": CURRENT,
        "all_checks_passed": all(v.get("all_checks_passed", False) for v in versions.values())
                             and live.get("all_checks_passed", True),
        "n_checks": sum(len(v.get("checks", [])) for v in versions.values()) + len(live.get("checks", [])),
        "versions": versions,
        "live_cost_run": live,
        "llm_cost": {"requests": (llm_cost.get("llm_usage") or {}).get("requests"),
                     "note": "0 requests: every Claude answer came from fixtures/llm/ (not shared). No Claude cost or "
                             "latency has been measured; its latency figures are cache lookups and are not comparable "
                             "with local NLI inference."},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "member_a_metrics_verification.json").write_text(json.dumps(report, indent=2, default=str))
    make_figures(versions, d)

    print(f"checks passed: {report['all_checks_passed']} ({report['n_checks']} checks)")
    for key, v in versions.items():
        for ch in v.get("checks", []):
            if not ch["ok"]:
                print("  FAIL:", key, ch)
        di = v.get("denominator_issue")
        if di:
            t, r = di["potential-pile-on_scoped_to_24_targets"], di["pile-on-reply_scoped_to_240_replies"]
            print(f"{key:<7} target TP/FP/FN/TN={t['tp']}/{t['fp']}/{t['fn']}/{t['tn']}  "
                  f"reply TP/FP/FN/TN={r['tp']}/{r['fp']}/{r['fn']}/{r['tn']}  "
                  f"reply R={r['recall']} CI={r['ci95_recall']}")
    return 0 if report["all_checks_passed"] else 1


# ---------------------------------------------------------------- figures
def _style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=7)
    ax.yaxis.grid(True, color=GRID, lw=0.6)
    ax.set_axisbelow(True)


VCOL = {"v3": "#b3b3b3", "v4_nli": BLUE, "v4_llm": ORANGE}
VSHORT = {"v3": "v3 (historical)", "v4_nli": "v4 local NLI (default)", "v4_llm": "v4 Claude (opt-in)"}


def _scoped(v, which):
    di = v["denominator_issue"]
    blk = di["potential-pile-on_scoped_to_24_targets" if which == "t" else "pile-on-reply_scoped_to_240_replies"]
    return {k: blk[k] for k in ("tp", "fp", "fn", "tn")}


def make_figures(versions, d):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    FIG.mkdir(parents=True, exist_ok=True)
    vs = [k for k in VERSIONS if "denominator_issue" in versions.get(k, {})]

    # 1. precision and recall per label, per version, with Wilson 95% CIs (accuracy deliberately omitted)
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.5), dpi=170, sharey=True)
    for ax, (which, title) in zip(axes, [("t", "potential-pile-on (24 target posts, 4 positive)"),
                                         ("r", "pile-on-reply (240 replies/quotes, 16 positive)")]):
        w = 0.26
        for k, key in enumerate(vs):
            cm = _scoped(versions[key], which)
            rc = rates(**cm)
            for i, met in enumerate(("precision", "recall")):
                v = rc[met]
                x = i + (k - (len(vs) - 1) / 2) * w
                if v is None:
                    continue
                ax.bar(x, v, width=w - 0.03, color=VCOL[key], label=VSHORT[key] if (i == 0 and which == "t") else None)
                ci = rc.get(f"ci95_{met}")
                if ci:
                    ax.errorbar(x, v, yerr=[[v - ci[0]], [ci[1] - v]], fmt="none", ecolor=INK2, lw=0.8, capsize=2)
                frac = f"{cm['tp']}/{cm['tp'] + cm['fp']}" if met == "precision" else f"{cm['tp']}/{cm['tp'] + cm['fn']}"
                ax.text(x, (ci[1] if ci else v) + 0.025, frac, ha="center", va="bottom", fontsize=6, color=INK)
        ax.set_xticks([0, 1], ["precision", "recall"], fontsize=7.5, color=INK)
        ax.set_ylim(0, 1.18)
        ax.set_yticks([0, .25, .5, .75, 1])
        ax.set_title(title, fontsize=7.5, color=INK)
        _style(ax)
    fig.legend(fontsize=7, frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, -0.01))
    fig.suptitle("Member A labeler by version on its DEVELOPMENT set (same 24 conversations used for tuning)\n"
                 "bars = reported counts rescoped per label; whiskers = Wilson 95% CI; fractions = TP / denominator",
                 fontsize=7.5, color=INK, x=0.02, ha="left")
    fig.tight_layout(rect=(0, 0.07, 1, 0.93))
    fig.savefig(FIG / "member_a_label_performance.png")
    plt.close(fig)

    # 2. scoped confusion matrices for the current version (and Claude), per label
    rows = [k for k in ("v4_nli", "v4_llm") if k in vs]
    fig, axes = plt.subplots(len(rows), 2, figsize=(6.4, 2.6 * len(rows)), dpi=170, squeeze=False)
    for ri, key in enumerate(rows):
        for ci_, (which, title) in enumerate([("t", "potential-pile-on: 24 target posts"),
                                              ("r", "pile-on-reply: 240 replies/quotes")]):
            ax = axes[ri][ci_]
            cm = _scoped(versions[key], which)
            grid = [[cm["tp"], cm["fn"]], [cm["fp"], cm["tn"]]]
            names = [["TP", "FN"], ["FP", "TN"]]
            for i in range(2):
                for j in range(2):
                    ax.add_patch(plt.Rectangle((j - .48, i - .48), .96, .96,
                                               color="#f2f2f2" if i == j else "#fbe9e2", lw=0))
                    ax.text(j, i, f"{grid[i][j]}\n{names[i][j]}", ha="center", va="center", fontsize=10, color=INK)
            ax.set_xlim(-.5, 1.5); ax.set_ylim(1.5, -.5)
            ax.set_xticks([0, 1], ["predicted +", "predicted −"], fontsize=7)
            ax.set_yticks([0, 1], ["actual +", "actual −"], fontsize=7)
            ax.tick_params(length=0, colors=INK2)
            for sp in ax.spines.values():
                sp.set_visible(False)
            ax.set_title(f"{VSHORT[key]}: {title}", fontsize=7, color=INK)
    fig.text(0.5, 0.01, "Development set (in-sample). Each label is scored only on rows that can carry it "
             "(metrics.json pools all 264 rows, inflating TN).", ha="center", fontsize=6, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(FIG / "member_a_confusion_matrices.png")
    plt.close(fig)

    # 3. errors by case type, per version (counts, with denominators)
    cts = sorted({c for k in vs for c in versions[k]["per_case_type_errors"]},
                 key=lambda c: -max(versions[k]["per_case_type_errors"].get(c, {}).get("false_negatives", 0)
                                    + versions[k]["per_case_type_errors"].get(c, {}).get("false_positives", 0) for k in vs))
    n_of = d.case_type.value_counts().to_dict()
    fig, ax = plt.subplots(figsize=(6.6, 2.9), dpi=170)
    h = 0.26
    for k, key in enumerate(vs):
        e = versions[key]["per_case_type_errors"]
        for y, c in enumerate(cts):
            fn = e.get(c, {}).get("false_negatives", 0)
            fp = e.get(c, {}).get("false_positives", 0)
            yy = y + (k - (len(vs) - 1) / 2) * h
            ax.barh(yy, fn + fp, height=h - 0.03, color=VCOL[key], label=VSHORT[key] if y == 0 else None)
            kind = "FP" if fp and not fn else "FN" if fn and not fp else "FN+FP" if fn else ""
            ax.text(fn + fp + 0.12, yy, f"{fn + fp} {kind}".strip(), va="center", fontsize=5.8, color=INK)
    ax.set_yticks(range(len(cts)), [f"{c} (n={n_of.get(c)})" for c in cts], fontsize=7, color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, 14)
    ax.set_xlabel("rows wrong", fontsize=7, color=INK2)
    ax.set_title("Errors by case type and version (development set; all other case types: 0 errors in every version)",
                 fontsize=7, color=INK, loc="left")
    ax.legend(fontsize=6.5, frameon=False, loc="lower right")
    _style(ax)
    ax.yaxis.grid(False); ax.xaxis.grid(True, color=GRID, lw=0.6)
    fig.tight_layout()
    fig.savefig(FIG / "member_a_errors_by_case_type.png")
    plt.close(fig)

    # 4. class imbalance (same data for every version)
    pos_threads = d[(d.role == "target") & d.pos].thread_id
    rep = d[d.role != "target"]
    in_pos = rep.thread_id.isin(pos_threads)
    groups = [("target posts\n(n=24)", int(d[d.role == "target"].pos.sum()), int((~d[d.role == "target"].pos).sum())),
              ("all replies\n(n=240)", int(rep.pos.sum()), int((~rep.pos).sum())),
              ("replies in the 4\npile-on threads (n=40)", int(rep[in_pos].pos.sum()), int((~rep[in_pos].pos).sum())),
              ("replies in the 20\nother threads (n=200)", int(rep[~in_pos].pos.sum()), int((~rep[~in_pos].pos).sum()))]
    fig, ax = plt.subplots(figsize=(6.2, 2.8), dpi=170)
    for y, (name, p, n) in enumerate(groups):
        tot = p + n
        ax.barh(y, p / tot, color=ORANGE, height=0.55, label="positive" if y == 0 else None)
        ax.barh(y, n / tot, left=p / tot + 0.004, color="#c9c9c9", height=0.55, label="negative" if y == 0 else None)
        ax.text(1.02, y, f"{p} positive / {n} negative", va="center", fontsize=6.5, color=INK)
    ax.set_yticks(range(len(groups)), [g[0] for g in groups], fontsize=6.5, color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.45)
    ax.set_xticks([0, .25, .5, .75, 1], ["0%", "25%", "50%", "75%", "100%"])
    ax.set_title("Class balance: positives are rare overall and confined to 4 conversations", fontsize=7.5, color=INK, loc="left")
    ax.legend(fontsize=6.5, frameon=False, loc="upper center", bbox_to_anchor=(0.4, -0.12), ncol=2)
    _style(ax)
    ax.yaxis.grid(False)
    fig.tight_layout()
    fig.savefig(FIG / "member_a_class_balance.png")
    plt.close(fig)


if __name__ == "__main__":
    sys.exit(main())
