"""
Computational-efficiency benchmark for pile-on predictors (offline inference cost).

  python evaluation/benchmark.py --all                 # every available predictor, isolated subprocesses
  python evaluation/benchmark.py --predictor member_a --repeats 5
  python evaluation/benchmark.py --predictor discovery_ref --scaling 10 100 300 1000

Measures, per predictor:
  * initialisation time (constructing/loading the predictor, e.g. model download/load), separate from inference
  * per-scenario latency over --repeats passes: mean, median, p95, max; per-post mean
  * total time for one pass over the dataset; throughput (posts/s)
  * peak memory: process max RSS (OS-level, includes native/ML allocations) and Python-heap peak (tracemalloc)
  * network calls made DURING inference (http.client, requests and httpx are instrumented), so a labeler
    that silently calls Bluesky or a hosted API is caught
  * optional scaling curve: latency vs. number of interactions in one synthetic thread
Live data-fetching cost (API calls/bytes per collected scenario) is reported separately from
the collector manifests in datasets/raw/*/manifest.json.

Each predictor runs in a fresh subprocess with --all, so memory numbers do not leak between systems.
Results: results/benchmarks/<name>.json and results/benchmarks/summary.md
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import resource
import subprocess
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / "results" / "benchmarks"


# ---------------------------------------------------------------- network instrumentation
class NetCounter:
    """Counts outbound HTTP requests made through http.client, requests or httpx."""

    def __init__(self):
        self.calls = 0
        self._patches = []

    def __enter__(self):
        import http.client
        orig = http.client.HTTPConnection.request

        def counted(conn, *a, **k):
            self.calls += 1
            return orig(conn, *a, **k)
        http.client.HTTPConnection.request = counted
        self._patches.append((http.client.HTTPConnection, "request", orig))
        try:
            import httpx
            orig_send = httpx.Client.send

            def counted_send(client, *a, **k):
                self.calls += 1
                return orig_send(client, *a, **k)
            httpx.Client.send = counted_send
            self._patches.append((httpx.Client, "send", orig_send))
        except ImportError:
            pass
        return self

    def __exit__(self, *exc):
        for obj, name, orig in reversed(self._patches):
            setattr(obj, name, orig)


def max_rss_mb() -> float:
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(r / (1024 * 1024) if sys.platform == "darwin" else r / 1024, 1)   # macOS: bytes, Linux: KiB


def environment() -> dict:
    env = {"python": platform.python_version(), "platform": platform.platform(),
           "machine": platform.machine(), "cpu_count": os.cpu_count()}
    try:
        env["cpu"] = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True,
                                    text=True).stdout.strip() or platform.processor()
        env["ram_gb"] = round(int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True,
                                                 text=True).stdout.strip()) / 2**30, 1)
    except Exception:
        try:
            import psutil
            env["ram_gb"] = round(psutil.virtual_memory().total / 2**30, 1)
        except Exception:
            pass
    try:
        import torch
        env["torch"] = torch.__version__
        env["accelerator"] = ("cuda" if torch.cuda.is_available() else
                              "mps" if torch.backends.mps.is_available() else "cpu")
    except ImportError:
        env["torch"] = None
        env["accelerator"] = "cpu (torch not installed)"
    return env


# ---------------------------------------------------------------- benchmark core
def synthetic_thread(n: int, pool: list[str], seed: int = 0) -> dict:
    """A single label-free scenario with n interactions from n/2 distinct authors (scaling test)."""
    rng = random.Random(seed)
    base = datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()
    posts = [{"scenario_id": f"SCALE{n}", "post_id": f"scale:{n}:root", "target_id": "scale:T", "author_id": "scale:T",
              "timestamp": datetime.fromtimestamp(base, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "text": "a post that receives many replies", "reply_to_id": "", "interaction_type": "root",
              "quoted_post_id": "", "author_relationship_to_target": "self", "source": "synthetic",
              "post_url": "", "parent_text": "", "collection_method": "synthetic_scripted", "observed_at": ""}]
    for i in range(n):
        posts.append({**posts[0], "post_id": f"scale:{n}:{i}", "author_id": f"scale:a{rng.randrange(max(1, n // 2))}",
                      "timestamp": datetime.fromtimestamp(base + 20 * i, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "text": rng.choice(pool), "reply_to_id": f"scale:{n}:root", "interaction_type": "reply",
                      "author_relationship_to_target": "none", "parent_text": posts[0]["text"]})
    return {"scenario_id": f"SCALE{n}", "target_id": "scale:T", "posts": posts}


def bench_one(name: str, repeats: int, scaling: list[int], split: str) -> dict:
    from evaluate import load_split, resolve_predictor
    from labeler_adapter import scenario_records
    from metrics import percentile

    rss_start = max_rss_mb()
    t0 = time.perf_counter()
    with NetCounter() as net_init:
        predict, is_mock, desc = resolve_predictor(name)
    init_s = time.perf_counter() - t0
    rss_after_init = max_rss_mb()

    posts, _ = load_split(split)
    records = scenario_records(posts)
    n_posts = sum(len(r["posts"]) for r in records)
    lat, per_post, pass_times = [], [], []
    tracemalloc.start()
    with NetCounter() as net_inf:
        for _ in range(repeats):
            t_pass = time.perf_counter()
            for r in records:
                t = time.perf_counter()
                predict(r)
                dt = time.perf_counter() - t
                lat.append(dt)
                per_post.append(dt / len(r["posts"]))
            pass_times.append(time.perf_counter() - t_pass)
    _, py_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    scale = []
    if scaling:
        pool = [p["text"] for r in records for p in r["posts"] if p["interaction_type"] != "root" and p["text"]]
        for n in scaling:
            sc = synthetic_thread(n, pool)
            ts = []
            for _ in range(max(1, min(repeats, 3))):
                t = time.perf_counter()
                predict(sc)
                ts.append(time.perf_counter() - t)
            scale.append({"n_interactions": n, "median_s": round(sorted(ts)[len(ts) // 2], 5)})

    ms = lambda x: round(x * 1000, 3) if x is not None else None  # noqa: E731
    return {
        "predictor": name, "description": desc, "is_mock": is_mock,
        "watermark": "MOCK - not a real labeler result" if is_mock else None,
        "measured_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "split": split, "n_scenarios": len(records), "n_posts": n_posts, "repeats": repeats,
        "batch_size": "1 scenario per call (sequential)",
        "init_s": round(init_s, 4),
        "latency_ms_per_scenario": {"mean": ms(sum(lat) / len(lat)), "median": ms(percentile(lat, 50)),
                                    "p95": ms(percentile(lat, 95)), "max": ms(max(lat))},
        "latency_ms_per_post": {"mean": ms(sum(per_post) / len(per_post)), "median": ms(percentile(per_post, 50)),
                                "p95": ms(percentile(per_post, 95))},
        "pass_total_s": {"mean": round(sum(pass_times) / len(pass_times), 4), "min": round(min(pass_times), 4)},
        "throughput_posts_per_s": round(n_posts / (sum(pass_times) / len(pass_times)), 1),
        "memory": {"max_rss_mb_process": max_rss_mb(), "rss_mb_before_init": rss_start,
                   "rss_mb_after_init": rss_after_init, "python_heap_peak_mb_inference": round(py_peak / 2**20, 2)},
        "network_calls": {"during_init": net_init.calls, "during_inference": net_inf.calls,
                          "per_scenario": round(net_inf.calls / (len(records) * repeats), 3)},
        "scaling": scale,
        "environment": environment(),
    }


def collection_costs() -> list[dict]:
    """API cost of LIVE data collection, from collector manifests (separate from inference)."""
    out = []
    for m in sorted((ROOT / "datasets" / "raw").glob("*/manifest.json")):
        d = json.loads(m.read_text())
        n = max(d.get("scenarios_collected", 0), 1)
        api = d.get("api", {})
        out.append({"run_id": d["run_id"], "scenarios": d.get("scenarios_collected"), "posts": d.get("posts"),
                    "network_calls": api.get("network_calls"), "cache_hits": api.get("cache_hits"),
                    "calls_per_scenario": round((api.get("network_calls", 0) + api.get("cache_hits", 0)) / n, 2),
                    "mb_downloaded": round(api.get("bytes", 0) / 1e6, 3), "by_method": api.get("by_method"),
                    "authenticated": d.get("authenticated")})
    return out


def write_summary(results: list[dict]) -> None:
    lines = ["# Benchmark summary (auto-generated by `python evaluation/benchmark.py --all`)", "",
             f"Environment: {json.dumps(results[0]['environment']) if results else 'n/a'}", "",
             "Offline inference on the evaluation set (one scenario per call, sequential). "
             "No network responses involved unless a predictor makes calls (counted below).", "",
             "| Predictor | init (s) | ms/scenario mean | median | p95 | ms/post mean | posts/s | max RSS MB | py-heap peak MB | net calls/scen. |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        L, P = r["latency_ms_per_scenario"], r["latency_ms_per_post"]
        lines.append(f"| {r['predictor']}{' ⚠MOCK' if r['is_mock'] else ''} | {r['init_s']} | {L['mean']} | {L['median']} | "
                     f"{L['p95']} | {P['mean']} | {r['throughput_posts_per_s']} | {r['memory']['max_rss_mb_process']} | "
                     f"{r['memory']['python_heap_peak_mb_inference']} | {r['network_calls']['per_scenario']} |")
    if any(r["scaling"] for r in results):
        ns = sorted({s["n_interactions"] for r in results for s in r["scaling"]})
        lines += ["", "## Scaling: median latency (s) for one thread with N interactions", "",
                  "| Predictor | " + " | ".join(f"N={n}" for n in ns) + " |", "|---|" + "---|" * len(ns)]
        for r in results:
            d = {s["n_interactions"]: s["median_s"] for s in r["scaling"]}
            lines.append(f"| {r['predictor']} | " + " | ".join(str(d.get(n, "—")) for n in ns) + " |")
    costs = collection_costs()
    if costs:
        lines += ["", "## Live data-collection cost (from collector manifests; separate from inference)", "",
                  "| Run | scenarios | posts | network calls | cache hits | API calls/scenario | MB | authenticated |",
                  "|---|---|---|---|---|---|---|---|"]
        for c in costs:
            lines.append(f"| {c['run_id']} | {c['scenarios']} | {c['posts']} | {c['network_calls']} | {c['cache_hits']} | "
                         f"{c['calls_per_scenario']} | {c['mb_downloaded']} | {c['authenticated']} |")
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--predictor")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--split", default="all", choices=["dev", "heldout", "all"],
                    help="timing does not use labels, so the full dataset is fine")
    ap.add_argument("--scaling", type=int, nargs="*", default=[10, 100, 300, 1000])
    ap.add_argument("--json-out", type=Path)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.all:
        names = ["baseline:volume", "baseline:hostile_lexicon", "baseline:volume_authors", "discovery_ref", "mock"]
        if (ROOT / "policy_proposal_labeler.py").exists():
            names.insert(4, "member_a")
        results = []
        for n in names:
            tmp = OUT / f"{n.replace(':', '_')}.json"
            cmd = [sys.executable, __file__, "--predictor", n, "--repeats", str(args.repeats), "--split", args.split,
                   "--json-out", str(tmp), "--scaling", *map(str, args.scaling)]
            print(f"benchmarking {n} …", flush=True)
            subprocess.run(cmd, check=True)
            results.append(json.loads(tmp.read_text()))
        write_summary(results)
        print((OUT / "summary.md").read_text())
        return
    if not args.predictor:
        ap.error("give --predictor or --all")
    r = bench_one(args.predictor, args.repeats, args.scaling, args.split)
    path = args.json_out or OUT / f"{args.predictor.replace(':', '_')}.json"
    path.write_text(json.dumps(r, indent=2))
    if not args.json_out:
        print(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
