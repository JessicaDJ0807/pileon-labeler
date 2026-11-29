"""
Build the evaluation dataset: data.csv, scenario_labels.csv, the dev/held-out splits,
the files that are safe to hand to Member A, and dataset statistics.

Sources merged:
  1. Synthetic scenarios (src/synthetic_scenarios.py), always included, source=synthetic.
  2. Real collected posts (optional): --real-posts CSV(s) from src/collect_data.py,
     included ONLY for scenarios with human-adjudicated labels.
     Real scenarios without adjudicated labels stay in the annotation queue and are
     never given invented labels.

Usage (from the project root):
  python src/prepare_dataset.py                      # build (respects the frozen split, if any)
  python src/prepare_dataset.py --freeze             # build and freeze the held-out split
  python src/prepare_dataset.py --real-posts datasets/raw/<run>/real_posts.csv
Human labels in datasets/annotations/adjudicated_{scenarios,posts}.csv (from src/annotation.py
adjudicate) are applied automatically and override designer-intended synthetic labels.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from schema import (INTERACTIONS, PILE_ON_TO_GT, POST_FIELDS, SCENARIO_FIELDS,  # noqa: E402
                    SchemaError, load_csv, validate_posts, validate_scenarios)
from synthetic_scenarios import SCENARIOS  # noqa: E402

SEED = 5342                      # course number; fixed for reproducibility
HELDOUT_FRACTION = 0.30
SYNTHETIC_START = datetime(2026, 9, 1, 14, 0, tzinfo=timezone.utc)
# Fixed "observed_at" for synthetic rows so rebuilds are byte-identical.
SYNTHETIC_OBSERVED_AT = "2026-11-28T00:00:00Z"
FREEZE_FILE = ROOT / "datasets" / "held_out" / "FROZEN.json"
NEAR_DUP_MIN_LEN = 25            # shorter texts ("lol", "🤡") legitimately repeat
NEAR_DUP_RATIO = 0.90


# ---------------------------------------------------------------- synthetic -> rows
def _iso(t: datetime | None) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ") if t else ""


def _author_id(sid: str, key: str) -> str:
    if key.startswith("crew:"):
        return f"syn:user:crew:{key.split(':', 1)[1]}"
    return f"syn:user:{sid}:{key}"


def synthetic_rows(scenarios=SCENARIOS) -> tuple[list[dict], list[dict]]:
    """Expand the compact scenario definitions into post rows and scenario-label rows."""
    post_rows, scen_rows = [], []
    for n, sc in enumerate(scenarios):
        sid = sc["id"]
        start = SYNTHETIC_START + timedelta(days=n)
        target_key = sc.get("target", "T")
        target_id = _author_id(sid, target_key)
        gt = PILE_ON_TO_GT[sc["pile_on"]]
        posts = sc["posts"]
        first_root = next(i for i, p in enumerate(posts) if p[1] == "root")
        ids = [f"syn:{sid}:p{i:02d}" for i in range(len(posts))]
        texts = [p[5] for p in posts]
        tags = set(sc.get("tags", []))
        rows = []
        for i, p in enumerate(posts):
            author, kind, minute, pa, dt, text = p[:6]
            extra = p[6] if len(p) > 6 else {}
            reply_to = quoted = parent_text = ""
            if kind == "reply":
                parent = extra.get("parent", first_root)
                reply_to, parent_text = ids[parent], texts[parent]
            elif kind == "quote":
                quoted, parent_text = ids[first_root], texts[first_root]
            if author == target_key:
                rel = "self"
            else:
                rel = extra.get("rel", sc.get("rel_default", "unknown"))
            author_id = "" if extra.get("author_missing") else _author_id(sid, author)
            ts = None if minute is None else start + timedelta(minutes=minute)
            if minute is None:
                tags.add("missing_timestamp")
            if author_id == "":
                tags.add("missing_author")
            if kind in ("quote", "mention"):
                tags.add(kind)
            if kind == "root" and text == "":
                tags.add("missing_context")
            rows.append({
                "scenario_id": sid, "post_id": ids[i], "target_id": target_id,
                "author_id": author_id, "timestamp": _iso(ts), "text": text,
                "reply_to_id": reply_to, "ground_truth": gt, "interaction_type": kind,
                "quoted_post_id": quoted, "author_relationship_to_target": rel,
                "personal_attack": pa, "directed_at_target": dt,
                "category": sc["cat"], "bucket": sc["bucket"], "stress_tags": "",
                "source": "synthetic", "post_url": "", "parent_text": parent_text,
                "annotation_notes": "synthetic; designer-intended labels pending human review",
                "collection_method": "synthetic_scripted", "split": "",
                "observed_at": SYNTHETIC_OBSERVED_AT, "label_source": "designer_intended",
                "group_id": sc.get("group", sid),
            })
        tag_str = ";".join(sorted(tags))
        for r in rows:
            r["stress_tags"] = tag_str
        post_rows += rows
        scen_rows.append({
            "scenario_id": sid, "group_id": sc.get("group", sid), "category": sc["cat"],
            "bucket": sc["bucket"], "pile_on": sc["pile_on"],
            "recommended_action": sc["action"], "rationale": sc["rationale"],
            "review_status": "Pending", "label_source": "designer_intended",
            "target_type": sc.get("target_type", "unknown"), "source": "synthetic",
            "split": "", "truncated": str(bool(sc.get("truncated", False))).lower(),
            "stress_tags": tag_str,
        })
    return post_rows, scen_rows


# ---------------------------------------------------------------- human labels / real data
ADJ_SCEN = ROOT / "datasets" / "annotations" / "adjudicated_scenarios.csv"
ADJ_POSTS = ROOT / "datasets" / "annotations" / "adjudicated_posts.csv"


def bucket_for(category: str, pile_on: str) -> str:
    """Planning bucket for real scenarios (annotators assign the category)."""
    fixed = {"C02": "legit_criticism", "C03": "high_volume_benign", "C04": "single_account"}
    if category in fixed:
        return fixed[category]
    if category in ("C01", "C08", "C09") and pile_on == "Yes":
        return "clear_pile_on"
    return "mixed_ambiguous"


def load_human_labels() -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    scen = load_csv(ADJ_SCEN) if ADJ_SCEN.exists() else None
    posts = load_csv(ADJ_POSTS) if ADJ_POSTS.exists() else None
    if scen is not None:
        scen = scen[scen.label_source == "human_adjudicated"]
    return scen, posts


def apply_human_labels(posts: pd.DataFrame, scen: pd.DataFrame, human_scen, human_posts):
    """Human-adjudicated labels override designer-intended ones (the human label wins).

    Returns updated frames and a list of (scenario_id, designer, human) disagreements.
    """
    changes = []
    if human_scen is not None and len(human_scen):
        h = human_scen.set_index("scenario_id")
        for i, r in scen.iterrows():
            if r.scenario_id not in h.index:
                continue
            hr = h.loc[r.scenario_id]
            if r.pile_on != hr.pile_on:
                changes.append((r.scenario_id, r.pile_on, hr.pile_on))
            for c in ("pile_on", "recommended_action", "rationale", "review_status", "label_source"):
                scen.at[i, c] = hr[c]
        gt = dict(zip(scen.scenario_id, scen.pile_on.map(PILE_ON_TO_GT)))
        posts["ground_truth"] = posts.scenario_id.map(gt)
        done = set(h.index)
        posts.loc[posts.scenario_id.isin(done), "label_source"] = "human_adjudicated"
    if human_posts is not None and len(human_posts):
        hp = human_posts.set_index("post_id")
        for c in ("personal_attack", "directed_at_target"):
            m = posts.post_id.map(hp[c]) if c in hp else None
            if m is not None:
                posts[c] = m.where(m.notna() & (m != ""), posts[c])
    return posts, scen, changes


def real_rows(posts_csv: Path, labels: pd.DataFrame | None) -> tuple[list[dict], list[dict]]:
    """Real posts, keeping ONLY scenarios that have human-adjudicated labels."""
    posts = load_csv(posts_csv)
    if labels is None:
        labels = pd.DataFrame(columns=["scenario_id"])
    keep = set(labels.scenario_id) & set(posts.scenario_id)
    dropped = sorted(set(posts.scenario_id) - keep)
    if dropped:
        print(f"[real] {len(dropped)} collected scenarios have no adjudicated label yet; "
              f"excluded from data.csv (still in the annotation queue)")
    posts = posts[posts.scenario_id.isin(keep)].copy()
    if posts.empty:
        return [], []
    lab = labels.set_index("scenario_id")
    posts["ground_truth"] = posts.scenario_id.map(lambda s: PILE_ON_TO_GT[lab.at[s, "pile_on"]])
    posts["category"] = posts.scenario_id.map(lambda s: lab.at[s, "category"])
    posts["bucket"] = posts.scenario_id.map(lambda s: bucket_for(lab.at[s, "category"], lab.at[s, "pile_on"]))
    posts["label_source"] = "human_adjudicated"
    posts["group_id"] = posts.scenario_id
    scen = []
    for sid in sorted(keep):
        r = lab.loc[sid]
        scen.append({"scenario_id": sid, "group_id": sid, "category": r.category,
                     "bucket": bucket_for(r.category, r.pile_on), "pile_on": r.pile_on,
                     "recommended_action": r.recommended_action, "rationale": r.rationale,
                     "review_status": r.review_status, "label_source": "human_adjudicated",
                     "target_type": "unknown", "source": "real", "split": "",
                     "truncated": str("truncated" in ";".join(posts[posts.scenario_id == sid].stress_tags)).lower(),
                     "stress_tags": ";".join(sorted({t for x in posts[posts.scenario_id == sid].stress_tags
                                                     for t in x.split(";") if t}))})
    return posts[POST_FIELDS].to_dict("records"), scen


# ---------------------------------------------------------------- derived scenario stats
def add_scenario_counts(posts: pd.DataFrame, scen: pd.DataFrame) -> pd.DataFrame:
    """Fill n_posts / n_interactions / n_distinct_interactors from the post rows."""
    scen = scen.copy()
    g = posts.groupby("scenario_id")
    scen["n_posts"] = scen.scenario_id.map(g.size()).astype(int).astype(str)
    inter = posts[posts.interaction_type.isin(INTERACTIONS)]
    scen["n_interactions"] = scen.scenario_id.map(inter.groupby("scenario_id").size()).fillna(0).astype(int).astype(str)

    def distinct(df):
        known = set(df.loc[df.author_id != "", "author_id"])
        return len(known) + int((df.author_id == "").sum())   # each deleted author counted once per row
    scen["n_distinct_interactors"] = scen.scenario_id.map(
        inter.groupby("scenario_id").apply(distinct, include_groups=False)).fillna(0).astype(int).astype(str)
    return scen


# ---------------------------------------------------------------- split
def assign_splits(scen: pd.DataFrame, seed: int = SEED, frac: float = HELDOUT_FRACTION,
                  frozen: dict | None = None) -> dict[str, str]:
    """Group-level split, stratified by (bucket, pile_on) of each group.

    Scenarios already in a frozen manifest keep their split. New groups are split with the
    same procedure. Returns {scenario_id: split}.
    """
    frozen = frozen or {}
    assignment = {s: frozen[s] for s in scen.scenario_id if s in frozen}
    new = scen[~scen.scenario_id.isin(assignment)]
    groups = new.groupby("group_id").first()[["bucket", "pile_on"]]
    strata = defaultdict(list)
    for gid, r in groups.sort_index().iterrows():
        strata[(r.bucket, r.pile_on)].append(gid)
    rng = random.Random(seed)
    held_groups = set()
    for key in sorted(strata):
        gids = strata[key][:]
        rng.shuffle(gids)
        n_hold = int(round(len(gids) * frac))
        held_groups.update(gids[:n_hold])
    for _, r in new.iterrows():
        assignment[r.scenario_id] = "heldout" if r.group_id in held_groups else "dev"
    return assignment


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", re.sub(r"@\S+|https?://\S+", "", text.lower())).strip()


def near_duplicates_across_splits(posts: pd.DataFrame) -> list[tuple[str, str, float]]:
    """(dev post_id, heldout post_id, similarity) for long texts that nearly repeat across splits."""
    dev = [(r.post_id, _norm(r.text)) for r in posts[posts.split == "dev"].itertuples()]
    held = [(r.post_id, _norm(r.text)) for r in posts[posts.split == "heldout"].itertuples()]
    dev = [(i, t) for i, t in dev if len(t) >= NEAR_DUP_MIN_LEN]
    held = [(i, t) for i, t in held if len(t) >= NEAR_DUP_MIN_LEN]
    out = []
    for hid, ht in held:
        for did, dt in dev:
            if abs(len(ht) - len(dt)) > 0.2 * max(len(ht), len(dt)):
                continue
            r = SequenceMatcher(None, ht, dt).ratio()
            if r >= NEAR_DUP_RATIO:
                out.append((did, hid, round(r, 3)))
    return out


def _sha(df: pd.DataFrame) -> str:
    return hashlib.sha256(df.to_csv(index=False).encode()).hexdigest()


# ---------------------------------------------------------------- stats
def dataset_stats(posts: pd.DataFrame, scen: pd.DataFrame) -> dict:
    def vc(s):
        return {k: int(v) for k, v in s.value_counts().sort_index().items()}
    tags = sorted({t for s in scen.stress_tags for t in s.split(";") if t})
    return {
        "n_posts": int(len(posts)),
        "n_interactions": int(posts.interaction_type.isin(INTERACTIONS).sum()),
        "n_scenarios": int(len(scen)),
        "n_groups": int(scen.group_id.nunique()),
        "posts_by_source": vc(posts.source),
        "scenarios_by_source": vc(scen.source),
        "scenarios_by_label": vc(scen.pile_on),
        "scenarios_by_bucket": vc(scen.bucket),
        "scenarios_by_category": vc(scen.category),
        "scenarios_by_split": vc(scen.split),
        "scenarios_by_split_and_label": {sp: vc(scen[scen.split == sp].pile_on) for sp in sorted(set(scen.split))},
        "posts_by_split": vc(posts.split),
        "posts_by_interaction_type": vc(posts.interaction_type),
        "post_level_personal_attack": vc(posts[posts.interaction_type.isin(INTERACTIONS)].personal_attack),
        "post_level_directed": vc(posts[posts.interaction_type.isin(INTERACTIONS)].directed_at_target),
        "scenarios_by_review_status": vc(scen.review_status),
        "scenarios_by_label_source": vc(scen.label_source),
        "stress_tags_covered": tags,
        "interactions_per_scenario": {
            "min": int(scen.n_interactions.astype(int).min()),
            "median": float(scen.n_interactions.astype(int).median()),
            "max": int(scen.n_interactions.astype(int).max())},
    }


# ---------------------------------------------------------------- main
def build(args) -> dict:
    p_rows, s_rows = synthetic_rows()
    human_scen, human_posts = load_human_labels()
    for f in args.real_posts or []:
        rp, rs = real_rows(Path(f), human_scen)
        p_rows += rp
        s_rows += rs
    posts = pd.DataFrame(p_rows, columns=POST_FIELDS).fillna("")
    scen = pd.DataFrame(s_rows).fillna("")
    posts, scen, label_changes = apply_human_labels(posts, scen, human_scen, human_posts)
    scen = add_scenario_counts(posts, scen)

    frozen = json.loads(FREEZE_FILE.read_text()) if FREEZE_FILE.exists() else None
    assignment = assign_splits(scen, frozen=frozen["scenario_split"] if frozen else None)
    scen["split"] = scen.scenario_id.map(assignment)
    posts["split"] = posts.scenario_id.map(assignment)
    scen = scen[SCENARIO_FIELDS].sort_values("scenario_id").reset_index(drop=True)
    posts = posts.sort_values(["scenario_id", "post_id"]).reset_index(drop=True)

    errors = validate_posts(posts) + validate_scenarios(scen)
    if errors:
        raise SchemaError("\n".join(errors))
    dups = near_duplicates_across_splits(posts)
    if dups:
        raise SchemaError(f"near-duplicate texts across splits: {dups[:5]}")

    held_labels = scen[scen.split == "heldout"][["scenario_id", "pile_on"]]
    if frozen and _sha(held_labels) != frozen["heldout_label_sha256"] and not args.allow_heldout_label_change:
        raise SchemaError("held-out labels differ from the frozen manifest. If this is the planned "
                          "human-adjudication update (before any final evaluation), rerun with "
                          "--allow-heldout-label-change; the change is logged.")

    out = ROOT
    posts.to_csv(out / "data.csv", index=False)
    scen.to_csv(out / "scenario_labels.csv", index=False)
    for split, folder in (("dev", "development"), ("heldout", "held_out")):
        d = out / "datasets" / folder
        d.mkdir(parents=True, exist_ok=True)
        posts[posts.split == split].to_csv(d / f"data_{split}.csv", index=False)
        scen[scen.split == split].to_csv(d / f"scenario_labels_{split}.csv", index=False)

    # Files safe to hand to Member A: dev with labels, held-out without any label column.
    fa = out / "datasets" / "for_member_a"
    fa.mkdir(parents=True, exist_ok=True)
    posts[posts.split == "dev"].to_csv(fa / "data_dev_labeled.csv", index=False)
    blind = posts[posts.split == "heldout"].copy()
    for c in ("ground_truth", "personal_attack", "directed_at_target", "annotation_notes",
              "category", "bucket", "stress_tags", "label_source"):
        blind[c] = ""
    blind.to_csv(fa / "data_heldout_UNLABELED.csv", index=False)

    stats = dataset_stats(posts, scen)
    stats["near_duplicates_across_splits"] = len(dups)
    stats["seed"] = SEED
    stats["heldout_fraction_target"] = HELDOUT_FRACTION
    stats["frozen"] = bool(frozen) or args.freeze
    stats["designer_vs_human_label_changes"] = [list(c) for c in label_changes]
    (out / "results" / "metrics").mkdir(parents=True, exist_ok=True)
    (out / "results" / "metrics" / "dataset_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False))

    if args.freeze or (frozen and args.allow_heldout_label_change):
        manifest = {
            "frozen_at": frozen["frozen_at"] if frozen else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "seed": SEED,
            "scenario_split": dict(zip(scen.scenario_id, scen.split)),
            "heldout_label_sha256": _sha(held_labels),
            "label_updates": (frozen or {}).get("label_updates", []),
        }
        if frozen and args.allow_heldout_label_change:
            manifest["label_updates"].append(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        FREEZE_FILE.write_text(json.dumps(manifest, indent=2))
    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--real-posts", nargs="*", help="real_posts.csv file(s) from collect_data.py; only "
                    "scenarios with labels in datasets/annotations/adjudicated_scenarios.csv are used")
    ap.add_argument("--freeze", action="store_true", help="write datasets/held_out/FROZEN.json")
    ap.add_argument("--allow-heldout-label-change", action="store_true",
                    help="accept changed held-out labels (only for human adjudication before final eval)")
    args = ap.parse_args()
    s = build(args)
    print(f"posts={s['n_posts']} (interactions={s['n_interactions']}) scenarios={s['n_scenarios']} "
          f"groups={s['n_groups']}")
    print(f"labels={s['scenarios_by_label']} split={s['scenarios_by_split']}")
    print(f"split x label={s['scenarios_by_split_and_label']}")
    print(f"stress tags covered ({len(s['stress_tags_covered'])}): {', '.join(s['stress_tags_covered'])}")
    print("wrote data.csv, scenario_labels.csv, datasets/{development,held_out,for_member_a}/, "
          "results/metrics/dataset_stats.json")


if __name__ == "__main__":
    main()
