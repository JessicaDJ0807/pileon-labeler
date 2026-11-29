"""
Shared schema definitions and validation for the pile-on evaluation dataset.

Used by src/prepare_dataset.py (on write) and evaluation/evaluate.py (on read), so the
same rules apply everywhere. See docs/data_schema.md for field semantics.
"""
from __future__ import annotations

import re
from datetime import datetime

import pandas as pd

# The assumed assignment schema comes first, in this order.
CORE_POST_FIELDS = ["scenario_id", "post_id", "target_id", "author_id", "timestamp",
                    "text", "reply_to_id", "ground_truth"]
EXTENDED_POST_FIELDS = ["interaction_type", "quoted_post_id", "author_relationship_to_target",
                        "personal_attack", "directed_at_target", "category", "bucket",
                        "stress_tags", "source", "post_url", "parent_text", "annotation_notes",
                        "collection_method", "split", "observed_at", "label_source", "group_id"]
POST_FIELDS = CORE_POST_FIELDS + EXTENDED_POST_FIELDS

SCENARIO_FIELDS = ["scenario_id", "group_id", "category", "bucket", "pile_on",
                   "recommended_action", "rationale", "review_status", "label_source",
                   "target_type", "source", "split", "n_posts", "n_interactions",
                   "n_distinct_interactors", "truncated", "stress_tags"]

INTERACTION_TYPES = {"root", "reply", "quote", "mention", "context"}
INTERACTIONS = {"reply", "quote", "mention"}          # rows that react to the target
TERNARY = {"Yes", "No", "Uncertain"}
GROUND_TRUTH = {"pile_on", "not_pile_on", "uncertain"}
PILE_ON_TO_GT = {"Yes": "pile_on", "No": "not_pile_on", "Uncertain": "uncertain"}
RELATIONSHIPS = {"self", "mutual", "follower", "following", "none", "unknown"}
SOURCES = {"real", "synthetic", "adapted"}
SPLITS = {"dev", "heldout"}
ACTIONS = {"label", "review", "no_label"}
REVIEW_STATUS = {"Pending", "Reviewed", "Adjudicated"}
LABEL_SOURCES = {"designer_intended", "human_adjudicated", "pending"}
BUCKETS = {"clear_pile_on", "legit_criticism", "high_volume_benign", "single_account",
           "mixed_ambiguous"}
CATEGORY_RE = re.compile(r"^C(0[1-9]|10)$")


class SchemaError(ValueError):
    """Raised when a dataset file violates the documented schema."""


def parse_ts(value: str):
    """Parse an ISO-8601 timestamp; return None for ''. Raises ValueError if malformed."""
    if value is None or value == "":
        return None
    t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError(f"timestamp without UTC offset: {value!r}")
    return t


def load_csv(path) -> pd.DataFrame:
    """Read a dataset CSV with every column as a string and '' for missing values."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _check_enum(df, col, allowed, errors, allow_empty=False):
    bad = df[~df[col].isin(allowed | ({""} if allow_empty else set()))]
    for _, r in bad.head(5).iterrows():
        errors.append(f"{col}={r[col]!r} not in {sorted(allowed)} (post {r.get('post_id', r.get('scenario_id'))})")


def validate_posts(df: pd.DataFrame, strict: bool = True) -> list[str]:
    """Return a list of schema problems in a post-level frame (empty list = valid).

    strict=True also enforces the extended columns; strict=False only needs the 8 core columns
    (for minimal files a teammate might hand over).
    """
    errors: list[str] = []
    required = POST_FIELDS if strict else CORE_POST_FIELDS
    missing = [c for c in required if c not in df.columns]
    if missing:
        return [f"missing columns: {missing}"]

    for col in ("scenario_id", "post_id", "target_id"):
        empty = df[df[col].str.strip() == ""]
        if len(empty):
            errors.append(f"{len(empty)} rows with empty {col}")
    dups = df[df.duplicated("post_id", keep=False)]
    if len(dups):
        errors.append(f"duplicate post_id: {sorted(set(dups.post_id))[:5]}")
    _check_enum(df, "ground_truth", GROUND_TRUTH, errors)

    for i, ts in df["timestamp"].items():
        try:
            parse_ts(ts)
        except ValueError as e:
            errors.append(f"bad timestamp in post {df.at[i, 'post_id']}: {e}")

    # reply_to_id must point at a post in the same scenario when it is present
    ids_by_scenario = df.groupby("scenario_id")["post_id"].apply(set).to_dict()
    for _, r in df[df.reply_to_id != ""].iterrows():
        if r.reply_to_id not in ids_by_scenario.get(r.scenario_id, set()):
            errors.append(f"post {r.post_id}: reply_to_id {r.reply_to_id} not in scenario {r.scenario_id}")

    # every scenario has exactly one ground-truth value and one target
    for col in ("ground_truth", "target_id"):
        multi = df.groupby("scenario_id")[col].nunique()
        for sid in multi[multi > 1].index:
            errors.append(f"scenario {sid} has inconsistent {col}")

    if not strict:
        return errors

    _check_enum(df, "interaction_type", INTERACTION_TYPES, errors)
    _check_enum(df, "author_relationship_to_target", RELATIONSHIPS, errors)
    _check_enum(df, "source", SOURCES, errors)
    _check_enum(df, "split", SPLITS, errors)
    _check_enum(df, "label_source", LABEL_SOURCES, errors)
    _check_enum(df, "bucket", BUCKETS, errors)
    _check_enum(df, "personal_attack", TERNARY, errors, allow_empty=True)
    _check_enum(df, "directed_at_target", TERNARY, errors, allow_empty=True)
    bad_cat = df[~df.category.str.match(CATEGORY_RE)]
    if len(bad_cat):
        errors.append(f"bad category codes: {sorted(set(bad_cat.category))[:5]}")

    # synthetic rows must never carry a real-looking URL or AT-URI
    syn = df[df.source == "synthetic"]
    if (syn.post_url != "").any() or syn.post_id.str.startswith("at://").any():
        errors.append("synthetic rows must not have post_url or at:// ids")
    # each scenario must sit wholly in one split
    split_n = df.groupby("scenario_id")["split"].nunique()
    for sid in split_n[split_n > 1].index:
        errors.append(f"scenario {sid} spans multiple splits")
    roots = df[df.interaction_type == "root"].groupby("scenario_id").size()
    for sid in set(df.scenario_id) - set(roots.index):
        errors.append(f"scenario {sid} has no root post")
    return errors


def validate_scenarios(df: pd.DataFrame) -> list[str]:
    """Return a list of schema problems in scenario_labels.csv."""
    errors: list[str] = []
    missing = [c for c in SCENARIO_FIELDS if c not in df.columns]
    if missing:
        return [f"missing columns: {missing}"]
    if df.scenario_id.duplicated().any():
        errors.append("duplicate scenario_id in scenario labels")
    _check_enum(df, "pile_on", TERNARY, errors)
    _check_enum(df, "recommended_action", ACTIONS, errors)
    _check_enum(df, "review_status", REVIEW_STATUS, errors)
    _check_enum(df, "label_source", LABEL_SOURCES, errors)
    _check_enum(df, "split", SPLITS, errors)
    empty_rationale = df[df.rationale.str.strip() == ""]
    if len(empty_rationale):
        errors.append(f"{len(empty_rationale)} scenarios without rationale")
    # a "Reviewed"/"Adjudicated" status requires human labels; designer labels cannot claim it
    fake_review = df[(df.label_source == "designer_intended") & (df.review_status != "Pending")]
    if len(fake_review):
        errors.append("designer_intended labels must keep review_status=Pending until humans review them")
    return errors
