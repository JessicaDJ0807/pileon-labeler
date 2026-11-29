"""
Classification metrics with explicit handling of uncertain ground truth, abstentions and
missing predictions. Pure Python, no sklearn dependency.

Conventions (scenario level; the post level uses the same functions):
  ground truth  ∈ {pile_on, not_pile_on, uncertain}
  prediction    ∈ {pile_on, not_pile_on, review}  or MISSING (no row for that id)

  * uncertain ground truth  -> excluded from binary metrics; reported separately
                               (ideal system behaviour there is `review`).
  * review (abstention)     -> abstain_policy: "exclude" (default; report coverage),
                               "positive" (review counts as a flag) or "negative".
  * missing prediction      -> missing_policy: "error" (default; counted as a WRONG
                               answer, never silently as negative) or "exclude".
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

POS, NEG, ABSTAIN, UNC = "pile_on", "not_pile_on", "review", "uncertain"
VALID_PRED = {POS, NEG, ABSTAIN}
MISSING = "__missing__"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """Wilson score interval for a proportion k/n (good for small n). None if n == 0."""
    if n == 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4))


def _ratio(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


@dataclass
class Confusion:
    tp: int = 0
    fp: int = 0
    tn: int = 0
    fn: int = 0

    @property
    def n(self) -> int:
        return self.tp + self.fp + self.tn + self.fn

    def metrics(self) -> dict:
        """All rates with explicit denominators; None when a denominator is zero."""
        tp, fp, tn, fn = self.tp, self.fp, self.tn, self.fn
        precision = _ratio(tp, tp + fp)
        recall = _ratio(tp, tp + fn)
        f1 = (round(2 * precision * recall / (precision + recall), 4)
              if precision is not None and recall is not None and (precision + recall) > 0 else
              (0.0 if (tp + fp) and (tp + fn) else None))
        return {
            "n": self.n, "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            "positives": tp + fn, "negatives": tn + fp,
            "accuracy": _ratio(tp + tn, self.n),          # / all evaluated
            "precision": precision,                        # / predicted positive
            "recall": recall,                              # / actual positive
            "f1": f1,
            "false_positive_rate": _ratio(fp, fp + tn),    # / actual negative
            "false_negative_rate": _ratio(fn, fn + tp),    # / actual positive
            "specificity": _ratio(tn, tn + fp),
            "ci95": {"accuracy": wilson(tp + tn, self.n), "precision": wilson(tp, tp + fp),
                     "recall": wilson(tp, tp + fn), "false_positive_rate": wilson(fp, fp + tn)},
        }


@dataclass
class EvalResult:
    confusion: Confusion
    counts: dict
    on_uncertain: dict
    per_item: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"metrics": self.confusion.metrics(), "counts": self.counts,
                "predictions_on_uncertain_ground_truth": self.on_uncertain}


def evaluate(gold: dict[str, str], pred: dict[str, str], abstain_policy: str = "exclude",
             missing_policy: str = "error") -> EvalResult:
    """Score predictions against ground truth, both keyed by the same id.

    gold: id -> pile_on | not_pile_on | uncertain
    pred: id -> pile_on | not_pile_on | review   (ids absent from pred are MISSING)
    """
    if abstain_policy not in {"exclude", "positive", "negative"}:
        raise ValueError(f"abstain_policy {abstain_policy!r}")
    if missing_policy not in {"error", "exclude"}:
        raise ValueError(f"missing_policy {missing_policy!r}")
    bad = {v for v in pred.values() if v not in VALID_PRED}
    if bad:
        raise ValueError(f"invalid prediction values {bad}; expected {sorted(VALID_PRED)}")
    unknown_ids = sorted(set(pred) - set(gold))

    cm = Confusion()
    counts = Counter()
    on_unc = Counter()
    per_item = []
    for item_id, g in sorted(gold.items()):
        p = pred.get(item_id, MISSING)
        counts[f"gold_{g}"] += 1
        if g == UNC:
            on_unc[p if p != MISSING else "missing"] += 1
            per_item.append((item_id, g, p, "uncertain_gt"))
            continue
        if p == MISSING:
            counts["missing_prediction"] += 1
            if missing_policy == "exclude":
                per_item.append((item_id, g, p, "missing_excluded"))
                continue
            # counted as wrong: a missed positive is FN, a missing negative is FP
            if g == POS:
                cm.fn += 1; outcome = "FN(missing)"
            else:
                cm.fp += 1; outcome = "FP(missing)"
            per_item.append((item_id, g, p, outcome))
            continue
        if p == ABSTAIN:
            counts["abstain"] += 1
            if abstain_policy == "exclude":
                per_item.append((item_id, g, p, "abstain_excluded"))
                continue
            p_bin = POS if abstain_policy == "positive" else NEG
        else:
            p_bin = p
        if g == POS and p_bin == POS:
            cm.tp += 1; outcome = "TP"
        elif g == NEG and p_bin == POS:
            cm.fp += 1; outcome = "FP"
        elif g == NEG and p_bin == NEG:
            cm.tn += 1; outcome = "TN"
        else:
            cm.fn += 1; outcome = "FN"
        per_item.append((item_id, g, p, outcome))

    decided = sum(1 for g in gold.values() if g != UNC)
    counts = dict(counts)
    counts.update({
        "n_gold_total": len(gold), "n_gold_decided": decided, "n_evaluated": cm.n,
        "coverage": _ratio(decided - counts.get("missing_prediction", 0) - counts.get("abstain", 0), decided),
        "predictions_for_unknown_ids": len(unknown_ids),
        "abstain_policy": abstain_policy, "missing_policy": missing_policy,
    })
    return EvalResult(cm, counts, dict(on_unc), per_item)


def all_policies(gold: dict, pred: dict) -> dict:
    """Metrics under every abstain policy (missing counted as error) for sensitivity reporting."""
    return {pol: evaluate(gold, pred, abstain_policy=pol).confusion.metrics()
            for pol in ("exclude", "positive", "negative")}


def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    """Cohen's kappa for two annotators' labels on the same items (any number of classes)."""
    if len(a) != len(b):
        raise ValueError("annotator label lists differ in length")
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    if pe == 1:
        return 1.0 if po == 1 else 0.0
    return round((po - pe) / (1 - pe), 4)


def percentile(values: list[float], q: float) -> float | None:
    """Linear-interpolated percentile (q in [0, 100]); None for an empty list."""
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * q / 100
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] if lo == hi else s[lo] + (s[hi] - s[lo]) * (k - lo)
