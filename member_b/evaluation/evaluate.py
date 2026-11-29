"""
Scenario-level (primary) and post-level (secondary) evaluation of pile-on predictors.

Examples (run from the project root):
  python evaluation/evaluate.py --suite                     # every available system, dev + held-out
  python evaluation/evaluate.py --predictor member_a --split heldout
  python evaluation/evaluate.py --predictor baseline:volume_authors --split dev
  python evaluation/evaluate.py --predictor path/to/file.py:predict_fn --split dev
  python evaluation/evaluate.py --predictions my_preds.csv --run-name team_batch --split heldout

Predictor names: member_a | discovery_ref | mock | baseline:<volume|hostile_lexicon|volume_authors>
                 | <file.py or module>:<callable>
Outputs (results/metrics/): <run>_<split>.json, <run>_<split>_predictions.csv,
                            summary.md / summary.json (suite), figures in results/figures/.

Safeguards: held-out evaluation requires the frozen split (datasets/held_out/FROZEN.json) and
frozen baseline thresholds; every held-out run is appended to results/metrics/heldout_eval_log.jsonl.
Mock results are written as MOCK_* and flagged is_mock=true.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import traceback
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
sys.path.insert(0, str(ROOT / "src"))

from labeler_adapter import (DEFAULT_PILE_ON_LABELS, load_callable, load_member_a,  # noqa: E402
                             normalize_output, parse_kwargs, predictions_from_csv,
                             scenario_records)
from metrics import MISSING, all_policies, evaluate  # noqa: E402
from schema import (INTERACTIONS, PILE_ON_TO_GT, SchemaError, load_csv,  # noqa: E402
                    validate_posts, validate_scenarios)

METRICS_DIR = ROOT / "results" / "metrics"
FIG_DIR = ROOT / "results" / "figures"
FREEZE_FILE = ROOT / "datasets" / "held_out" / "FROZEN.json"
PARTICIPANT_LABELS = set(DEFAULT_PILE_ON_LABELS) | {"pile-on-participant", "pile-on-reply"}  # "pile-on-reply" = Member A README


# ---------------------------------------------------------------- data
def load_split(split: str, data_path: Path = ROOT / "data.csv",
               labels_path: Path = ROOT / "scenario_labels.csv") -> tuple[pd.DataFrame, pd.DataFrame]:
    posts, scen = load_csv(data_path), load_csv(labels_path)
    errors = validate_posts(posts) + validate_scenarios(scen)
    if errors:
        raise SchemaError("dataset failed validation:\n" + "\n".join(errors[:20]))
    if split != "all":
        posts, scen = posts[posts.split == split], scen[scen.split == split]
    missing = set(posts.scenario_id) ^ set(scen.scenario_id)
    if missing:
        raise SchemaError(f"scenarios present in only one of data.csv / scenario_labels.csv: {sorted(missing)[:5]}")
    return posts.reset_index(drop=True), scen.reset_index(drop=True)


def gold_labels(scen: pd.DataFrame) -> dict[str, str]:
    return {r.scenario_id: PILE_ON_TO_GT[r.pile_on] for r in scen.itertuples()}


def post_gold(posts: pd.DataFrame) -> dict[str, str]:
    """Post-level gold for 'is this interaction a pile-on participant (directed personal attack)?'"""
    out = {}
    for r in posts[posts.interaction_type.isin(INTERACTIONS)].itertuples():
        if r.personal_attack == "" or r.directed_at_target == "":
            continue
        if r.personal_attack == "Yes" and r.directed_at_target == "Yes":
            out[r.post_id] = "pile_on"
        elif "No" in (r.personal_attack, r.directed_at_target):
            out[r.post_id] = "not_pile_on"
        else:
            out[r.post_id] = "uncertain"
    return out


def dataset_fingerprint(posts: pd.DataFrame, scen: pd.DataFrame) -> str:
    h = hashlib.sha256(posts.to_csv(index=False).encode() + scen.to_csv(index=False).encode())
    return h.hexdigest()[:16]


# ---------------------------------------------------------------- predictors
def resolve_predictor(name: str, kwargs: dict | None = None, aggregate: str = "any"):
    """Return (callable, is_mock, description)."""
    if name == "member_a":
        return load_member_a(kwargs=kwargs, aggregate=aggregate), False, "Member A policy_proposal_labeler.py"
    if name == "mock":
        from mock_predictor import mock_predict
        return mock_predict, True, "MOCK predictor (hash-based, no signal)"
    if name == "discovery_ref":
        from discovery_reference import DiscoveryReference
        return DiscoveryReference(), False, "A2 discovery.py v4 (patched), offline, keyword directedness fallback"
    if name.startswith("baseline:"):
        from baselines import load_frozen, make_baseline
        b = name.split(":", 1)[1]
        params = load_frozen()["baselines"][b]["params"]
        return make_baseline(b, params), False, f"baseline {b} {params}"
    return load_callable(name, kwargs), False, f"custom {name}"


def run_predictor(predict, records: list[dict]) -> tuple[dict, dict, dict, dict, list]:
    """Run predict on every scenario. Returns labels, scores, post_labels, timings, errors.

    A predictor that raises or returns None yields a MISSING prediction (never a negative).
    """
    labels, scores, post_labels, timings, errors = {}, {}, {}, {}, []
    for rec in records:
        t0 = time.perf_counter()
        try:
            out = predict(rec)
            dt = time.perf_counter() - t0
            if out is None:
                errors.append({"scenario_id": rec["scenario_id"], "error": "predictor returned None"})
                continue
            out = normalize_output(out)
        except Exception as e:  # noqa: BLE001 (report and keep evaluating)
            errors.append({"scenario_id": rec["scenario_id"], "error": f"{type(e).__name__}: {e}",
                           "trace": traceback.format_exc(limit=3)})
            continue
        timings[rec["scenario_id"]] = dt
        labels[rec["scenario_id"]] = out["label"]
        if out["score"] is not None:
            scores[rec["scenario_id"]] = out["score"]
        post_labels.update(out["post_labels"])
    return labels, scores, post_labels, timings, errors


# ---------------------------------------------------------------- evaluation
def breakdown(gold: dict, pred: dict, scen: pd.DataFrame, by: str) -> dict:
    out = {}
    for key, g in scen.groupby(by):
        ids = set(g.scenario_id)
        sub_gold = {k: v for k, v in gold.items() if k in ids}
        r = evaluate(sub_gold, {k: v for k, v in pred.items() if k in ids})
        m = r.confusion.metrics()
        out[key] = {"n_scenarios": len(ids), "n_decided": r.counts["n_gold_decided"],
                    "tp": m["tp"], "fp": m["fp"], "tn": m["tn"], "fn": m["fn"],
                    "abstain": r.counts.get("abstain", 0), "missing": r.counts.get("missing_prediction", 0),
                    "accuracy": m["accuracy"], "errors": m["fp"] + m["fn"]}
    return out


def evaluate_run(run_name: str, split: str, predict=None, predictions_csv: Path | None = None,
                 is_mock: bool = False, description: str = "", write: bool = True) -> dict:
    posts, scen = load_split(split)
    if split in ("heldout", "all"):
        guard_heldout()
    gold = gold_labels(scen)
    records = scenario_records(posts)
    timings, errors, post_labels, scores = {}, [], {}, {}
    if predictions_csv:
        labels, scores = predictions_from_csv(predictions_csv)
        unknown = set(labels) - set(gold)
        labels = {k: v for k, v in labels.items() if k in gold}
        if unknown:
            errors.append({"scenario_id": "*", "error": f"{len(unknown)} prediction ids not in this split (ignored)"})
    else:
        labels, scores, post_labels, timings, errors = run_predictor(predict, records)

    primary = evaluate(gold, labels)                         # abstain excluded, missing = error
    result = {
        "run_name": run_name, "split": split, "is_mock": is_mock,
        "watermark": "MOCK - not a real labeler result" if is_mock else None,
        "predictor": description,
        "evaluated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset_fingerprint": dataset_fingerprint(posts, scen),
        "ground_truth_provenance": scen.label_source.value_counts().to_dict(),
        "n_posts": int(len(posts)), "n_scenarios": int(len(scen)),
        "scenario_level": primary.to_dict(),
        "scenario_level_by_abstain_policy": all_policies(gold, labels),
        "missing_excluded": evaluate(gold, labels, missing_policy="exclude").confusion.metrics(),
        "by_bucket": breakdown(gold, labels, scen, "bucket"),
        "by_category": breakdown(gold, labels, scen, "category"),
        "prediction_errors": errors,
        "timing_s": {"total": round(sum(timings.values()), 4),
                     "mean_per_scenario": round(sum(timings.values()) / len(timings), 6) if timings else None},
    }
    pg = post_gold(posts)
    if post_labels:
        ppred = {pid: ("pile_on" if set(labs) & PARTICIPANT_LABELS else "not_pile_on")
                 for pid, labs in post_labels.items() if pid in pg}
        result["post_level"] = evaluate(pg, ppred).to_dict()
    else:
        result["post_level"] = {"note": "predictor returned no post-level labels; post-level metrics not computed",
                                "gold_counts": pd.Series(list(pg.values())).value_counts().to_dict()}

    per = pd.DataFrame(primary.per_item, columns=["scenario_id", "gold", "pred", "outcome"])
    per["pred"] = per.pred.replace({MISSING: "MISSING"})
    per["score"] = per.scenario_id.map(scores)
    per = per.merge(scen[["scenario_id", "bucket", "category", "pile_on", "stress_tags", "n_interactions",
                          "n_distinct_interactors", "rationale"]], on="scenario_id", how="left")
    if write:
        METRICS_DIR.mkdir(parents=True, exist_ok=True)
        stem = f"{run_name}_{split}"
        (METRICS_DIR / f"{stem}.json").write_text(json.dumps(result, indent=2, default=str))
        per.to_csv(METRICS_DIR / f"{stem}_predictions.csv", index=False)
        plot_confusion(result, FIG_DIR / f"confusion_{stem}.png")
        if split in ("heldout", "all"):
            with (METRICS_DIR / "heldout_eval_log.jsonl").open("a") as f:
                f.write(json.dumps({"run": run_name, "split": split, "at": result["evaluated_at"],
                                    "fingerprint": result["dataset_fingerprint"], "is_mock": is_mock}) + "\n")
    result["_per_item"] = per
    return result


def guard_heldout():
    if not FREEZE_FILE.exists():
        raise SystemExit("held-out split is not frozen (run `python src/prepare_dataset.py --freeze`).")
    if not (METRICS_DIR / "frozen_thresholds.json").exists():
        raise SystemExit("baseline thresholds are not frozen (run `python evaluation/baselines.py --tune`).")


# ---------------------------------------------------------------- output
def plot_confusion(result: dict, path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    m = result["scenario_level"]["metrics"]
    grid = [[m["tp"], m["fn"]], [m["fp"], m["tn"]]]
    fig, ax = plt.subplots(figsize=(3.6, 3.2), dpi=150)
    ax.imshow([[1, 0], [0, 1]], cmap="Greys", alpha=0.08, vmin=0, vmax=1)
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(grid[i][j]), ha="center", va="center", fontsize=16,
                    color="#1a7f37" if i == j else "#cf222e")
    ax.set_xticks([0, 1], ["pred: pile-on", "pred: not"])
    ax.set_yticks([0, 1], ["gold: pile-on", "gold: not"])
    title = f"{result['run_name']} ({result['split']})"
    ax.set_title(title + ("\nMOCK, NOT REAL" if result["is_mock"] else ""), fontsize=8)
    c = result["scenario_level"]["counts"]
    ax.set_xlabel(f"n={m['n']} | abstain={c.get('abstain', 0)} excl. | missing={c.get('missing_prediction', 0)} "
                  f"| uncertain gold={c.get('gold_uncertain', 0)} excl.", fontsize=6)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def fmt(x):
    return "—" if x is None else f"{x:.2f}"


def summary_table(results: list[dict]) -> str:
    lines = ["| System | Split | n | TP | FP | TN | FN | Abst. | Miss. | Acc | Prec | Rec | F1 | FPR |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        m, c = r["scenario_level"]["metrics"], r["scenario_level"]["counts"]
        name = r["run_name"] + (" ⚠MOCK" if r["is_mock"] else "")
        lines.append(f"| {name} | {r['split']} | {m['n']} | {m['tp']} | {m['fp']} | {m['tn']} | {m['fn']} | "
                     f"{c.get('abstain', 0)} | {c.get('missing_prediction', 0)} | {fmt(m['accuracy'])} | "
                     f"{fmt(m['precision'])} | {fmt(m['recall'])} | {fmt(m['f1'])} | {fmt(m['false_positive_rate'])} |")
    return "\n".join(lines)


def plot_comparison(results: list[dict], split: str, path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rs = [r for r in results if r["split"] == split]
    if not rs:
        return
    names = [r["run_name"] + ("\n(MOCK)" if r["is_mock"] else "") for r in rs]
    metrics = ["precision", "recall", "f1", "false_positive_rate"]
    colors = ["#2a78d6", "#1baf7a", "#eba01f", "#d6455a"]
    fig, ax = plt.subplots(figsize=(1.6 * len(rs) + 2, 3.4), dpi=150)
    w = 0.8 / len(metrics)
    for k, (met, col) in enumerate(zip(metrics, colors)):
        vals = [r["scenario_level"]["metrics"][met] or 0 for r in rs]
        xs = [i + (k - 1.5) * w for i in range(len(rs))]
        ax.bar(xs, vals, width=w, label=met.replace("_", " "), color=col)
        for x, v in zip(xs, vals):
            ax.text(x, v + 0.01, f"{v:.2f}", ha="center", va="bottom", fontsize=5)
    ax.set_xticks(range(len(rs)), names, fontsize=7)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("score")
    ax.set_title(f"Scenario-level pile-on detection, {split} split "
                 f"(uncertain gold & abstentions excluded)", fontsize=8)
    ax.legend(fontsize=7, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.18), frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def suite(include_mock: bool = True) -> list[dict]:
    systems = ["baseline:volume", "baseline:hostile_lexicon", "baseline:volume_authors", "discovery_ref"]
    member_a = (ROOT / "policy_proposal_labeler.py").exists()
    if member_a:
        systems.append("member_a")
    if include_mock:
        systems.append("mock")
    results = []
    for split in ("dev", "heldout"):
        for s in systems:
            fn, is_mock, desc = resolve_predictor(s)
            run = ("MOCK_" if is_mock else "") + s.replace("baseline:", "B_").replace(":", "_")
            r = evaluate_run(run, split, fn, is_mock=is_mock, description=desc)
            results.append(r)
    md = ["# Evaluation summary (auto-generated by `python evaluation/evaluate.py --suite`)", "",
          f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}. "
          f"Ground-truth provenance: {results[0]['ground_truth_provenance']}. "
          "**designer_intended = synthetic author's documented intent, not yet human-verified.**", "",
          f"Member A labeler present: **{member_a}**." + ("" if member_a else
          " Rows for Member A will appear once `policy_proposal_labeler.py` exists."), "",
          "Primary metric: scenario level; uncertain ground truth excluded; `review` abstentions excluded "
          "(coverage shown); missing predictions counted as errors.", "", summary_table(results), "",
          "Rows marked ⚠MOCK are pipeline checks with no signal. **Never report them as results.**"]
    (METRICS_DIR / "summary.md").write_text("\n".join(md) + "\n")
    (METRICS_DIR / "summary.json").write_text(json.dumps(
        [{k: v for k, v in r.items() if not k.startswith("_")} for r in results], indent=2, default=str))
    for split in ("dev", "heldout"):
        plot_comparison([r for r in results if not r["is_mock"]], split, FIG_DIR / f"comparison_{split}.png")
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite", action="store_true", help="run all available systems on dev and held-out")
    ap.add_argument("--no-mock", action="store_true", help="suite without the mock predictor")
    ap.add_argument("--predictor", help="member_a | mock | discovery_ref | baseline:<name> | file.py:fn")
    ap.add_argument("--predictions", type=Path, help="batch CSV: scenario_id,label[,score]")
    ap.add_argument("--predictor-kwargs", help="JSON kwargs if the predictor is a class")
    ap.add_argument("--aggregate", choices=["any", "root"], default="any",
                    help="how per-post labels become a scenario label (per-post labelers only)")
    ap.add_argument("--split", choices=["dev", "heldout", "all"], default="dev")
    ap.add_argument("--run-name")
    args = ap.parse_args()

    if args.suite:
        results = suite(include_mock=not args.no_mock)
        print(summary_table(results))
        print("\nwrote results/metrics/summary.md, per-run JSON/CSV, results/figures/")
        return
    if not (args.predictor or args.predictions):
        ap.error("give --suite, --predictor or --predictions")
    if args.predictions:
        r = evaluate_run(args.run_name or args.predictions.stem, args.split, predictions_csv=args.predictions,
                         description=f"batch file {args.predictions}")
    else:
        fn, is_mock, desc = resolve_predictor(args.predictor, parse_kwargs(args.predictor_kwargs), args.aggregate)
        run = args.run_name or (("MOCK_" if is_mock else "") + args.predictor.replace("baseline:", "B_")
                                .replace(":", "_").replace("/", "_").replace(".py", ""))
        r = evaluate_run(run, args.split, fn, is_mock=is_mock, description=desc)
    print(summary_table([r]))
    if r["prediction_errors"]:
        print(f"\n{len(r['prediction_errors'])} scenarios without a prediction (counted as errors):")
        for e in r["prediction_errors"][:5]:
            print(f"  {e['scenario_id']}: {e['error']}")
    print(f"\nwrote results/metrics/{r['run_name']}_{r['split']}.json")


if __name__ == "__main__":
    main()
