"""
Offline scaling benchmark of Member A's v4 copy-paste detector (pileon/signals.find_copy_clusters,
unmodified). It compares every stranger interaction with every existing cluster using difflib's
SequenceMatcher, so with mostly distinct texts the work grows ~quadratically with thread size.

Inputs are generated texts (no real posts): random word sequences of realistic reply length, either
all distinct (worst case: every text opens a new cluster) or with 20% copy-pasted from 3 templates.
No network, no paid API.

    .venv-a/bin/python evaluation/benchmark_copy_clusters.py
"""
from __future__ import annotations

import json
import platform
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from member_a_paths import A_ROOT  # noqa: E402

sys.path.insert(0, str(A_ROOT))
from pileon.signals import find_copy_clusters  # noqa: E402  (Member A, unmodified)

OUT = ROOT / "results" / "member_a_v4"
FIG = ROOT / "results" / "figures"
SIZES = [50, 100, 250, 500, 1000, 2000, 4000]
WORDS = ("the this that you your post take really just people think never always about what why how "
         "policy point thread reply idea wrong right fine good bad week today year work time thing "
         "said says read actually honestly literally maybe sure okay agree disagree source data "
         "claim argument article study city game show music book movie team cat dog coffee pizza").split()


def make_items(n: int, dup_share: float, seed: int = 5342) -> list[dict]:
    rng = random.Random(seed)
    templates = [" ".join(rng.choices(WORDS, k=rng.randint(10, 22))) for _ in range(3)]
    items = []
    for i in range(n):
        if rng.random() < dup_share:
            text = rng.choice(templates)
        else:
            text = " ".join(rng.choices(WORDS, k=rng.randint(6, 28)))
        items.append({"did": f"did:plc:bench{i}", "text": text, "kind": "reply"})
    return items


def time_it(items, repeats: int) -> float:
    runs = []
    for _ in range(repeats):
        t = time.perf_counter()
        find_copy_clusters(items)
        runs.append(time.perf_counter() - t)
    return statistics.median(runs)


def hardware() -> dict:
    info = {"python": platform.python_version(), "machine": platform.machine(), "system": platform.platform()}
    try:
        info["cpu"] = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True,
                                     text=True).stdout.strip()
        info["memory_gb"] = round(int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True,
                                                     text=True).stdout) / 2**30)
    except Exception:  # noqa: BLE001
        pass
    return info


def main():
    rows = []
    for n in SIZES:
        for label, dup in (("all distinct (worst case)", 0.0), ("20% copy-pasted", 0.2)):
            items = make_items(n, dup)
            reps = 3 if n <= 1000 else 1
            s = time_it(items, reps)
            rows.append({"n_interactions": n, "case": label, "seconds": round(s, 4), "repeats": reps,
                         "clusters_found": len(find_copy_clusters(items)) if n <= 1000 else None})
            print(f"n={n:>5} {label:<26} {s:8.3f} s")
    worst = [r for r in rows if r["case"].startswith("all")]
    # empirical growth exponent between consecutive sizes (2.0 = quadratic)
    import math
    exps = [round(math.log(b["seconds"] / a["seconds"]) / math.log(b["n_interactions"] / a["n_interactions"]), 2)
            for a, b in zip(worst, worst[1:]) if a["seconds"] > 0.005]
    out = {"function": "pileon.signals.find_copy_clusters (Member A v4, unmodified)",
           "hardware": hardware(), "results": rows,
           "worst_case_growth_exponents": exps,
           "context": {"member_a_real_threads": "~235-263 strangers per positive thread (data.csv notes)",
                       "v4_fetch_cap": "all direct replies + up to 300 quotes (QUOTE_PAGES=3)",
                       "runs_on": "every stranger interaction in stage 1 (not the 60-item NLI sample)"},
           "note": "Generated texts, not real posts. Real replies are shorter on average and SequenceMatcher "
                   "cost depends on text length, so absolute times are indicative."}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "copy_cluster_benchmark.json").write_text(json.dumps(out, indent=2))
    plot(rows, out["hardware"])   # replot with the real-text point: --replot
    print("growth exponents (worst case):", exps)


def plot(rows, hw, calib=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.2, 3.3), dpi=170)
    for (label, color, marker) in (("all distinct (worst case)", "#257de0", "o"), ("20% copy-pasted", "#f47230", "s")):
        r = [x for x in rows if x["case"] == label]
        ax.plot([x["n_interactions"] for x in r], [x["seconds"] for x in r], color=color, lw=2, marker=marker,
                ms=5, label=label)
        last = r[-1]
        ax.annotate(f"{last['seconds']:.0f} s", (last["n_interactions"], last["seconds"]), textcoords="offset points",
                    xytext=(-8, 4) if marker == "o" else (-8, -12), ha="right", fontsize=7, color="#191919")
    if calib:
        ax.plot([calib["n_interactions"]], [calib["seconds_median_of_3"]], marker="D", ms=6, color="#191919", ls="none",
                label=f"real reply text ({calib['n_interactions']} replies)")
    ax.axvspan(200, 300, color="#e6e6e6", lw=0)
    ax.text(250, ax.get_ylim()[1] * 0.92, "Member A's\nreal pile-ons", ha="center", va="top", fontsize=6.5, color="#666666")
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("stranger interactions in the thread", fontsize=7.5, color="#666666")
    ax.set_ylabel("seconds (median)", fontsize=7.5, color="#666666")
    ax.set_title(f"v4 copy-paste check: time vs. thread size (offline, {hw.get('cpu', hw['machine'])})",
                 fontsize=7.5, loc="left", color="#191919")
    ax.tick_params(labelsize=7, colors="#666666")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(True, which="major", color="#e6e6e6", lw=0.6)
    ax.legend(fontsize=7, frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(FIG / "member_a_v4_copy_cluster_scaling.png")


if __name__ == "__main__":
    if "--replot" in sys.argv:   # redraw from saved results (incl. real-text calibration) without re-timing
        saved = json.loads((OUT / "copy_cluster_benchmark.json").read_text())
        plot(saved["results"], saved["hardware"], saved.get("real_text_calibration"))
    else:
        main()
