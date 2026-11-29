"""
Simple EVALUATION BASELINES for scenario-level pile-on detection.

These are not production labelers and do not replace Member A's work. They exist to
answer: "does the multi-signal labeler beat obvious shortcuts?"

  B1 volume          : flag if #interactions (replies+quotes+mentions) >= V
  B2 hostile_lexicon : flag if #interactions matching a hostile-word lexicon >= H
  B3 volume_authors  : flag if #interactions >= V AND #distinct interacting accounts >= A

Thresholds are chosen on the DEVELOPMENT split only (max F1; ties -> higher precision, then the
stricter threshold) and frozen to results/metrics/frozen_thresholds.json before any held-out
evaluation. Re-tuning after a freeze requires --retune and is recorded.

  python evaluation/baselines.py --tune          # tune on dev and freeze
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
sys.path.insert(0, str(ROOT / "src"))

from labeler_adapter import NEG, POS, scenario_records  # noqa: E402
from metrics import evaluate  # noqa: E402
from schema import INTERACTIONS, load_csv  # noqa: E402

FROZEN = ROOT / "results" / "metrics" / "frozen_thresholds.json"

# A deliberately generic English insult/dismissal lexicon, written independently of
# discovery.py so the baseline does not share the detector's vocabulary.
HOSTILE_LEXICON = re.compile(
    r"\b(idiot\w*|stupid|moron\w*|loser\w*|pathetic|clown\w*|trash|garbage|disgusting|disgrace\w*|"
    r"liar|fraud|dumb|ugly|worthless|embarrassing|joke|scum|vile|hack|crook|corrupt|"
    r"shut up|log off|delete (your|ur) (account|acc)|go away|nobody asked|no one asked|"
    r"nobody cares|kill yourself|kys)\b|🤡", re.I)

GRID = {
    "volume": {"V": list(range(1, 31))},
    "hostile_lexicon": {"H": list(range(1, 11))},
    "volume_authors": {"V": list(range(1, 31)), "A": list(range(1, 21))},
}


def features(scenario: dict) -> dict:
    """Label-free scenario features used by the baselines."""
    inter = [p for p in scenario["posts"] if p["interaction_type"] in INTERACTIONS]
    known = {p["author_id"] for p in inter if p["author_id"] and p["author_id"] != scenario["target_id"]}
    anon = sum(1 for p in inter if not p["author_id"])
    return {
        "n_interactions": len(inter),
        "n_distinct_authors": len(known) + anon,
        "n_hostile": sum(bool(HOSTILE_LEXICON.search(p["text"] or "")) for p in inter),
    }


def make_baseline(name: str, params: dict):
    """Return predict(scenario) -> label for baseline `name` with fixed thresholds."""
    def predict(scenario: dict) -> dict:
        f = features(scenario)
        if name == "volume":
            hit = f["n_interactions"] >= params["V"]
        elif name == "hostile_lexicon":
            hit = f["n_hostile"] >= params["H"]
        elif name == "volume_authors":
            hit = f["n_interactions"] >= params["V"] and f["n_distinct_authors"] >= params["A"]
        else:
            raise KeyError(name)
        return {"label": POS if hit else NEG, "score": float(sum(f.values()))}
    predict.__name__ = f"baseline_{name}"
    return predict


def tune(dev_scenarios: list[dict], gold: dict[str, str]) -> dict:
    """Grid-search thresholds on dev; returns {name: {"params", "dev_metrics"}}."""
    out = {}
    for name, grid in GRID.items():
        best = None
        keys = sorted(grid)
        for values in product(*(grid[k] for k in keys)):
            params = dict(zip(keys, values))
            pred_fn = make_baseline(name, params)
            preds = {s["scenario_id"]: pred_fn(s)["label"] for s in dev_scenarios}
            m = evaluate(gold, preds).confusion.metrics()
            key = (m["f1"] or 0.0, m["precision"] or 0.0, sum(values))
            if best is None or key > best[0]:
                best = (key, params, m)
        out[name] = {"params": best[1], "dev_metrics": {k: best[2][k] for k in
                     ("n", "accuracy", "precision", "recall", "f1", "false_positive_rate")}}
    return out


def load_frozen() -> dict:
    if not FROZEN.exists():
        raise FileNotFoundError("baseline thresholds not frozen yet: run `python evaluation/baselines.py --tune`")
    return json.loads(FROZEN.read_text())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tune", action="store_true", help="tune on dev split and freeze thresholds")
    ap.add_argument("--retune", action="store_true", help="overwrite an existing freeze (logged)")
    args = ap.parse_args()
    if not args.tune:
        print(json.dumps(load_frozen(), indent=2))
        return
    if FROZEN.exists() and not args.retune:
        sys.exit(f"{FROZEN.relative_to(ROOT)} already frozen; pass --retune to overwrite (this is logged).")
    posts = load_csv(ROOT / "datasets" / "development" / "data_dev.csv")
    labels = load_csv(ROOT / "datasets" / "development" / "scenario_labels_dev.csv")
    from schema import PILE_ON_TO_GT
    gold = {r.scenario_id: PILE_ON_TO_GT[r.pile_on] for r in labels.itertuples()}
    res = tune(scenario_records(posts), gold)
    previous = json.loads(FROZEN.read_text()) if FROZEN.exists() else None
    record = {
        "frozen_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tuned_on": "datasets/development (dev split only; uncertain ground truth excluded)",
        "selection_rule": "max F1, ties -> higher precision -> stricter thresholds",
        "baselines": res,
        "retune_history": (previous or {}).get("retune_history", []) + (
            [previous["frozen_at"]] if previous else []),
    }
    FROZEN.parent.mkdir(parents=True, exist_ok=True)
    FROZEN.write_text(json.dumps(record, indent=2))
    for name, r in res.items():
        print(f"{name:16s} {r['params']}  dev F1={r['dev_metrics']['f1']} P={r['dev_metrics']['precision']} "
              f"R={r['dev_metrics']['recall']}")
    print(f"frozen -> {FROZEN.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
