"""
Adapter between the evaluation dataset and any pile-on predictor (Member A's labeler,
baselines, the mock, or the A2 discovery reference). Contract: docs/integration_contract.md

A *predictor* is any callable:
    predict(scenario: dict) -> str | dict
where `scenario` is a label-free record (see `scenario_records`) and the result is either
one of "pile_on" | "not_pile_on" | "review", or a dict
    {"label": <one of those>, "score": float | None, "post_labels": {post_id: [str, ...]}}

Member A's `policy_proposal_labeler.py` is wrapped automatically if it exposes ANY of:
  (A) predict_scenario(posts: list[dict]) -> str | dict        <- preferred
  (B) a class with .predict_scenario(posts) (constructed with --predictor-kwargs)
  (C) moderate_post(post: dict) -> list[str]  (starter-code style, one call per post);
      the scenario label is aggregated from the per-post labels (see `aggregate_post_labels`).
These are documented ASSUMPTIONS. If Member A picks a different signature, add a branch
here; do not change the evaluation code.
"""
from __future__ import annotations

import importlib
import importlib.util
import inspect
import json
import sys
from pathlib import Path
from typing import Callable

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from schema import parse_ts  # noqa: E402

POS, NEG, REVIEW = "pile_on", "not_pile_on", "review"
# Columns that carry ground truth or annotation; NEVER passed to a predictor.
LABEL_COLUMNS = {"ground_truth", "personal_attack", "directed_at_target", "annotation_notes",
                 "category", "bucket", "stress_tags", "label_source", "split", "group_id"}
# Default label strings for per-post labelers (configurable on the CLI).
DEFAULT_PILE_ON_LABELS = ("potential-pile-on", "pile-on", "pile_on")
DEFAULT_REVIEW_LABELS = ("pile-on-review", "needs-review", "review")


def _sort_key(row: dict):
    t = parse_ts(row["timestamp"]) if row.get("timestamp") else None
    return (t is None, t.timestamp() if t else 0.0, row["post_id"])


def scenario_records(posts: pd.DataFrame) -> list[dict]:
    """Group post rows into label-free scenario records, posts sorted by time (unknown last)."""
    clean = posts.drop(columns=[c for c in posts.columns if c in LABEL_COLUMNS])
    out = []
    for sid, g in clean.groupby("scenario_id", sort=True):
        rows = sorted(g.to_dict("records"), key=_sort_key)
        out.append({"scenario_id": sid, "target_id": rows[0]["target_id"], "posts": rows})
    return out


def normalize_output(result) -> dict:
    """Coerce a predictor's return value into {"label", "score", "post_labels"}."""
    if isinstance(result, str):
        result = {"label": result}
    if not isinstance(result, dict) or result.get("label") not in (POS, NEG, REVIEW):
        raise ValueError(f"predictor returned {result!r}; expected label in pile_on/not_pile_on/review")
    return {"label": result["label"], "score": result.get("score"),
            "post_labels": result.get("post_labels") or {}}


def aggregate_post_labels(post_labels: dict[str, list[str]], root_ids: set[str], mode: str = "any",
                          pile_on_labels=DEFAULT_PILE_ON_LABELS, review_labels=DEFAULT_REVIEW_LABELS) -> str:
    """Scenario label from per-post labels.

    mode="root": positive only if a root post carries a pile-on label.
    mode="any" : positive if any post in the scenario carries one.
    Review labels (without any pile-on label) -> "review". Otherwise "not_pile_on".
    """
    def has(ids, labels):
        return any(lab in labels for i in ids for lab in post_labels.get(i, []))
    ids = root_ids if mode == "root" else set(post_labels)
    if has(ids, pile_on_labels):
        return POS
    if has(set(post_labels), review_labels):
        return REVIEW
    return NEG


def wrap_per_post(moderate_post: Callable, mode: str = "any") -> Callable:
    """Turn a starter-code style moderate_post(post)->list[str] into a scenario predictor."""
    def predict(scenario: dict) -> dict:
        labels = {p["post_id"]: list(moderate_post(p) or []) for p in scenario["posts"]}
        roots = {p["post_id"] for p in scenario["posts"] if p["interaction_type"] == "root"}
        return {"label": aggregate_post_labels(labels, roots, mode), "score": None, "post_labels": labels}
    return predict


def wrap_posts_callable(fn: Callable) -> Callable:
    """predict_scenario(posts) -> scenario predictor."""
    return lambda scenario: fn(scenario["posts"])


def load_member_a(path: Path = ROOT / "policy_proposal_labeler.py", kwargs: dict | None = None,
                  aggregate: str = "any") -> Callable:
    """Find a usable entry point in Member A's labeler (see module docstring)."""
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: Member A's labeler is not available yet")
    spec = importlib.util.spec_from_file_location("policy_proposal_labeler", path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(mod)
    kwargs = kwargs or {}
    if callable(getattr(mod, "predict_scenario", None)):
        return wrap_posts_callable(mod.predict_scenario)
    for _, cls in inspect.getmembers(mod, inspect.isclass):
        if cls.__module__ == mod.__name__ and callable(getattr(cls, "predict_scenario", None)):
            return wrap_posts_callable(cls(**kwargs).predict_scenario)
    if callable(getattr(mod, "moderate_post", None)):
        return wrap_per_post(mod.moderate_post, aggregate)
    for _, cls in inspect.getmembers(mod, inspect.isclass):
        if cls.__module__ == mod.__name__ and callable(getattr(cls, "moderate_post", None)):
            return wrap_per_post(cls(**kwargs).moderate_post, aggregate)
    raise AttributeError("policy_proposal_labeler.py exposes none of predict_scenario / moderate_post; "
                         "see docs/integration_contract.md")


def load_callable(spec: str, kwargs: dict | None = None) -> Callable:
    """'path/to/file.py:name' or 'module:name'. A class is instantiated with kwargs."""
    target, _, name = spec.partition(":")
    if target.endswith(".py"):
        s = importlib.util.spec_from_file_location(Path(target).stem, target)
        mod = importlib.util.module_from_spec(s)
        sys.path.insert(0, str(Path(target).resolve().parent))
        s.loader.exec_module(mod)
    else:
        mod = importlib.import_module(target)
    obj = getattr(mod, name)
    return obj(**(kwargs or {})) if inspect.isclass(obj) else obj


def predictions_from_csv(path: Path) -> tuple[dict[str, str], dict[str, float]]:
    """Read a batch prediction file: scenario_id,label[,score]. Duplicate ids are an error."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    if df.scenario_id.duplicated().any():
        raise ValueError(f"duplicate scenario_id in {path}: {sorted(set(df[df.scenario_id.duplicated()].scenario_id))[:5]}")
    labels = dict(zip(df.scenario_id, df.label))
    scores = {r.scenario_id: float(r.score) for r in df.itertuples() if "score" in df.columns and r.score != ""}
    return labels, scores


def parse_kwargs(s: str | None) -> dict:
    return json.loads(s) if s else {}
