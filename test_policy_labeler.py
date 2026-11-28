"""
Evaluate the labeler on data.csv (URL,Labels[,case_type,notes]). Rows with empty
Labels are run but not scored.

    python test_policy_labeler.py data.csv
    python test_policy_labeler.py data.csv --mode replay
    python test_policy_labeler.py data.csv --mode replay --sweep
    python test_policy_labeler.py data.csv --emit_labels

Writes predictions.csv, metrics.json, review_queue.jsonl (and sweep.csv) to --out.
review_queue.jsonl has handles in it, don't publish it.
"""

import argparse
import csv
import json
import logging
import statistics
import sys
import time
from dataclasses import replace
from pathlib import Path

from pileon import config
from policy_proposal_labeler import PolicyProposalLabeler

try:
    import psutil
except ImportError:
    psutil = None


def load_rows(path):
    rows = []
    with open(path, newline="", encoding="utf-8") as fh:
        for raw in csv.DictReader(fh):
            url = (raw.get("URL") or "").strip()
            if not url or url.startswith("#"):
                continue
            label_cell = (raw.get("Labels") or "").strip()
            rows.append({
                "url": url,
                "expected": json.loads(label_cell) if label_cell else None,
                "case_type": (raw.get("case_type") or "").strip() or "unspecified",
                "notes": raw.get("notes") or "",
            })
    return rows


def memory_mb() -> float:
    if psutil:
        return psutil.Process().memory_info().rss / 1e6
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / 1e6 if sys.platform == "darwin" else peak / 1e3


def div(a, b):
    return round(a / b, 4) if b else None


def confusion(rows, is_expected, is_predicted):
    tp = fp = fn = tn = 0
    for r in rows:
        exp, pred = is_expected(r), is_predicted(r)
        tp += exp and pred
        fp += (not exp) and pred
        fn += exp and not pred
        tn += (not exp) and not pred
    precision, recall = div(tp, tp + fp), div(tp, tp + fn)
    f1 = div(2 * precision * recall, precision + recall) if precision and recall else None
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": precision, "recall": recall,
            "f1": f1, "false_positive_rate": div(fp, fp + tn),
            "accuracy": div(tp + tn, tp + fp + fn + tn)}


def compute_metrics(rows):
    scored = [r for r in rows if r["expected"] is not None and not r.get("error")]
    metrics = {
        "n_scored": len(scored),
        "exact_match_accuracy": div(sum(sorted(r["expected"]) == sorted(r["predicted"]) for r in scored),
                                          len(scored)),
        # did the URL get any label at all
        "any_label": confusion(scored, lambda r: bool(r["expected"]), lambda r: bool(r["predicted"])),
        "per_label": {lab: confusion(scored, lambda r, l=lab: l in r["expected"],
                                     lambda r, l=lab: l in r["predicted"]) for lab in config.ALL_LABELS},
        "per_case_type": {},
    }
    for case in sorted({r["case_type"] for r in scored}):
        subset = [r for r in scored if r["case_type"] == case]
        metrics["per_case_type"][case] = {
            "n": len(subset),
            "exact_match_accuracy": div(sum(sorted(r["expected"]) == sorted(r["predicted"])
                                                  for r in subset), len(subset)),
            "false_positives": sum(bool(r["predicted"]) and not r["expected"] for r in subset),
            "false_negatives": sum(bool(r["expected"]) and not r["predicted"] for r in subset),
        }
    return metrics


def cost_summary(rows, peak_mb, classifier_items, backend):
    latencies = [r["latency_s"] for r in rows if r.get("latency_s") is not None]
    calls = [r["api_calls"] for r in rows]
    kb = [r["approx_kb"] for r in rows]

    def pct(values, q):
        return round(sorted(values)[min(len(values) - 1, int(q * len(values)))], 3) if values else None

    return {
        "stage2_backend": backend,
        "posts": len(rows),
        "latency_s": {"mean": round(statistics.mean(latencies), 3) if latencies else None,
                      "median": pct(latencies, 0.5), "p95": pct(latencies, 0.95),
                      "max": round(max(latencies), 3) if latencies else None},
        "api_calls": {"total": sum(calls), "mean_per_post": round(statistics.mean(calls), 2) if calls else None},
        "approx_kb_received": {"total": round(sum(kb), 1), "mean_per_post": round(statistics.mean(kb), 1) if kb else None},
        "stage2_items_classified": classifier_items,
        "peak_memory_mb": round(peak_mb, 1),
        "errors": sum(bool(r.get("error")) for r in rows),
    }


def run_once(labeler, rows, emit=None):
    peak = memory_mb()
    for i, row in enumerate(rows, 1):
        before = labeler.gateway.stats.snapshot()
        start = time.perf_counter()
        try:
            trace = labeler.explain(row["url"])
            target_category = (trace["as_target"] or {}).get("category")
            participant = trace["as_participant"] or {}
            if participant and target_category == config.Category.LOW_ACTIVITY:
                target_category = f"reply:{participant.get('direction')}@{participant.get('parent_category')}"
            row.update(predicted=trace["labels"], error="",
                       category=target_category,
                       parent_category=(trace["as_participant"] or {}).get("parent_category"),
                       direction=(trace["as_participant"] or {}).get("direction"),
                       reasons=" | ".join((trace["as_target"] or {}).get("reasons", [])
                                          + (trace["as_participant"] or {}).get("reasons", [])))
            if emit and trace["labels"]:
                emit(row["url"], trace["labels"])
        except Exception as exc:  # noqa: BLE001
            row.update(predicted=[], error=f"{type(exc).__name__}: {exc}", category="error",
                       parent_category=None, direction=None, reasons="")
        stats = labeler.gateway.stats
        row["latency_s"] = round(time.perf_counter() - start, 3)
        row["api_calls"] = stats.api_calls - before.api_calls
        row["approx_kb"] = round((stats.approx_bytes - before.approx_bytes) / 1024, 1)
        peak = max(peak, memory_mb())
        status = "ok " if row["expected"] is None or sorted(row["expected"]) == sorted(row["predicted"]) else "MISS"
        print(f"[{i:>3}/{len(rows)}] {status} {row['latency_s']:>6.2f}s {row['api_calls']:>3} calls "
              f"{row['category'] or '':<32} {row['predicted']}  {row['url']}"
              + (f"  ERROR {row['error'][:80]}" if row["error"] else ""))
    return peak


def write_outputs(out_dir, rows, metrics, labeler):
    out_dir.mkdir(parents=True, exist_ok=True)
    fields = ["url", "case_type", "expected", "predicted", "category", "parent_category", "direction",
              "latency_s", "api_calls", "approx_kb", "error", "reasons", "notes"]
    with open(out_dir / "predictions.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow({**r, "expected": json.dumps(r["expected"]) if r["expected"] is not None else "",
                             "predicted": json.dumps(r["predicted"])})
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    with open(out_dir / "review_queue.jsonl", "w", encoding="utf-8") as fh:
        for entry in labeler.review_queue.values():
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def run_sweep(labeler, rows, out_dir):
    # evidence is cached, so this only reruns decide()
    original = labeler.thresholds
    grid = [replace(original, label_share=ls, mass_attackers=ma, min_attackers_to_label=mn)
            for ls in (0.20, 0.25, 0.30, 0.35) for ma in (30, 50) for mn in (5, 10, 20)]
    results = []
    for thresholds in grid:
        labeler.thresholds = thresholds
        trial = []
        for row in rows:
            if row["expected"] is None:
                continue
            try:
                predicted = labeler.moderate_post(row["url"])
            except Exception:  # noqa: BLE001
                continue
            trial.append({**row, "predicted": predicted, "error": ""})
        m = compute_metrics(trial)
        results.append({"label_share": thresholds.label_share, "mass_attackers": thresholds.mass_attackers,
                        "min_attackers": thresholds.min_attackers_to_label,
                        "n": m["n_scored"], "exact_match_accuracy": m["exact_match_accuracy"],
                        **{f"any_{k}": m["any_label"][k] for k in ("precision", "recall", "false_positive_rate")}})
    labeler.thresholds = original
    with open(out_dir / "sweep.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    print("\nthreshold sweep (any-label view):")
    for r in results:
        print(f"  label_share={r['label_share']:.2f} mass={r['mass_attackers']:>2} min_att={r['min_attackers']:>2}  "
              f"P={r['any_precision']}  R={r['any_recall']}  FPR={r['any_false_positive_rate']}")


def print_summary(metrics, cost, rows):
    any_label = metrics["any_label"]
    print("\n=== results ===")
    print(f"scored rows: {metrics['n_scored']}   exact-match accuracy: {metrics['exact_match_accuracy']}")
    print(f"any label   P={any_label['precision']}  R={any_label['recall']}  F1={any_label['f1']}  "
          f"FPR={any_label['false_positive_rate']}  (TP {any_label['tp']}, FP {any_label['fp']}, "
          f"FN {any_label['fn']}, TN {any_label['tn']})")
    for label, m in metrics["per_label"].items():
        print(f"{label:<18} P={m['precision']}  R={m['recall']}  F1={m['f1']}")
    for case, m in metrics["per_case_type"].items():
        print(f"  case {case:<22} n={m['n']:<3} acc={m['exact_match_accuracy']}  "
              f"FP={m['false_positives']}  FN={m['false_negatives']}")
    print(f"cost: {cost['latency_s']}  api_calls={cost['api_calls']}  peak_memory_mb={cost['peak_memory_mb']}  "
          f"stage2={cost['stage2_backend']}  errors={cost['errors']}")
    misses = [r for r in rows if r["expected"] is not None and sorted(r["expected"]) != sorted(r["predicted"])]
    if misses:
        print(f"\n{len(misses)} mismatches (see predictions.csv for reasons):")
        for r in misses[:20]:
            print(f"  expected {r['expected']} got {r['predicted']} [{r['category']}] {r['url']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("data_csv", nargs="?", default="data.csv")
    parser.add_argument("--input-dir", default="labeler-inputs/pile-on")
    parser.add_argument("--mode", default="auto", choices=["auto", "live", "replay"],
                        help="auto: record fixtures when missing; replay: offline only")
    parser.add_argument("--cache-dir", default=None, help="fixture folder (default: fixtures/)")
    parser.add_argument("--no-nli", action="store_true", help="keyword fallback for stage 2 (no torch)")
    parser.add_argument("--stage2", default="nli", choices=["nli", "llm"],
                        help="stage 2 classifier (default: nli, the local model). llm = Claude: opt-in, "
                             "sends post and reply text to Anthropic's API and needs ANTHROPIC_API_KEY "
                             "unless answers are cached in <cache-dir>/llm/")
    parser.add_argument("--llm-model", default=None, help="Claude model for --stage2 llm")
    parser.add_argument("--repeat-posts", type=int, default=config.REPEAT_POSTS)
    parser.add_argument("--limit", type=int, default=None, help="only the first N rows")
    parser.add_argument("--sweep", action="store_true", help="also evaluate alternative thresholds")
    parser.add_argument("--emit_labels", action="store_true", help="emit predicted labels to Bluesky")
    parser.add_argument("--out", default="results")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")

    client, emit = None, None
    if args.stage2 == "llm":   # ANTHROPIC_API_KEY may live in .env, even in replay mode
        from dotenv import load_dotenv
        load_dotenv()
    if args.mode != "replay" or args.emit_labels:
        from dotenv import load_dotenv
        from pileon.session import emit_post_labels, labeler_proxy, login
        load_dotenv(override=True)
        client = login()
    labeler = PolicyProposalLabeler(client, args.input_dir, cache_mode=args.mode, cache_dir=args.cache_dir,
                                    use_nli=not args.no_nli and args.stage2 == "nli",
                                    stage2=args.stage2, llm_model=args.llm_model,
                                    repeat_posts=args.repeat_posts)
    if args.emit_labels:
        proxy = labeler_proxy(client)
        emit = lambda url, labels: emit_post_labels(          # noqa: E731
            client, proxy, labeler.gateway.get_post(labeler.gateway.url_to_uri(url)), labels)

    rows = load_rows(args.data_csv)[: args.limit]
    print(f"{len(rows)} rows from {args.data_csv} | mode={args.mode} | stage2={labeler.classifier.backend}")
    peak = run_once(labeler, rows, emit)
    metrics = compute_metrics(rows)
    metrics["cost"] = cost_summary(rows, peak, labeler.classifier.items_classified, labeler.classifier.backend)
    if hasattr(labeler.classifier, "usage"):
        metrics["cost"]["llm_usage"] = labeler.classifier.usage
    metrics["thresholds"] = labeler.thresholds.__dict__
    out_dir = Path(args.out)
    write_outputs(out_dir, rows, metrics, labeler)
    print_summary(metrics, metrics["cost"], rows)
    if args.sweep:
        run_sweep(labeler, rows, out_dir)
    print(f"\nwrote {out_dir}/predictions.csv, metrics.json, review_queue.jsonl"
          + (", sweep.csv" if args.sweep else ""))


if __name__ == "__main__":
    main()
