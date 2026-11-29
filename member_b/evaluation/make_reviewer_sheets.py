"""
Blind reviewer sheets for the two-person label review (step 1 of docs/reviewer_instructions.md).

    python evaluation/make_reviewer_sheets.py              # real-data sheets (needs the private data.csv) + synthetic held-out
    python evaluation/make_reviewer_sheets.py --synthetic-all   # synthetic: all 54 scenarios, held-out first

Writes to results/review/:
  real_reviewer1.csv, real_reviewer2.csv         REAL Bluesky text: share privately, never commit
  synthetic_reviewer1.csv, synthetic_reviewer2.csv

What a reviewer sees (nothing else): an item id, the thread, whether it is the target post or a reply/quote,
the URL, the post text and the text it replies to, plus blank decision columns. Hidden: the drafted label,
case type, annotator notes, review priority and reason (all of which give the label away) and every model
prediction. Each reviewer gets a different order (replies shuffled within a thread; targets stay first, since
reply decisions depend on the thread decision).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from member_a_paths import REAL_DATA  # noqa: E402

OUT = ROOT / "results" / "review"
QUEUE = ROOT / "results" / "member_a_annotation_review_queue.csv"
SEEDS = {1: 5342, 2: 2435}

REAL_COLS = ["item_id", "thread", "role", "kind", "url", "replying_to_text", "text",
             "decision", "in_scope", "note"]
SYN_COLS = ["item_id", "card", "n_posts", "pile_on", "recommended_action", "in_scope", "note"]


def priority_ids(d: pd.DataFrame) -> set:
    """The short review set: every thread decision, every drafted positive, every BORDERLINE row, plus hard
    negatives so that being in the sheet does not reveal a reply's label (positives are < half the replies):
    all 24 targets, 16 positive replies, 5 BORDERLINE replies, the 10 'insult but thread is not a pile-on'
    replies, and 1 more criticism reply from each pile-on thread (seed 5342)."""
    rep = d[d.role != "target"]
    pos_threads = set(rep[rep.is_positive].thread_id)
    ids = set(d[d.role == "target"].example_id)
    ids |= set(rep[rep.is_positive].example_id)
    ids |= set(rep[rep.notes.str.contains("BORDERLINE")].example_id)
    ids |= set(rep[rep.case_type == "participant_attack_no_pileon"].example_id)
    crit = rep[(rep.case_type == "participant_critique") & rep.thread_id.isin(pos_threads) & ~rep.example_id.isin(ids)]
    ids |= set(crit.groupby("thread_id").sample(1, random_state=5342).example_id)
    return ids


def real_items(priority: bool = False) -> pd.DataFrame:
    sys.path.insert(0, str(ROOT / "evaluation"))
    from audit_member_a_data import load
    d = load()                                   # adds example_id / thread_id from the real data.csv
    if priority:
        items = d[d.example_id.isin(priority_ids(d))].copy()
        items["thread"] = items.thread_id.map(lambda t: f"t{int(t):02d}")
        items["role"] = items.role.map(lambda r: "TARGET" if r == "target" else "reply/quote")
        items["replying_to_text"] = items.parent_text
        items["item_id"] = items.example_id
        items["url"] = items.URL
        return items
    if not QUEUE.exists():
        raise SystemExit("run `python evaluation/audit_member_a_data.py` first (it builds the review queue)")
    q = pd.read_csv(QUEUE, dtype=str, keep_default_na=False)
    ids = set(q.example_id)
    threads = set(d[d.example_id.isin(ids)].thread_id)
    # every thread in the queue also gets its target post, so reply decisions have their thread context
    ids |= set(d[(d.role == "target") & d.thread_id.isin(threads)].example_id)
    items = d[d.example_id.isin(ids)].copy()
    items["thread"] = items.thread_id.map(lambda t: f"t{int(t):02d}")
    items["role"] = items.role.map(lambda r: "TARGET" if r == "target" else "reply/quote")
    items["replying_to_text"] = items.parent_text
    items["item_id"] = items.example_id
    items["url"] = items.URL
    return items


def real_sheet(items: pd.DataFrame, seed: int) -> pd.DataFrame:
    rng = random.Random(seed)
    threads = sorted(items.thread.unique())
    rng.shuffle(threads)
    rows = []
    for t in threads:
        g = items[items.thread == t]
        replies = g[g.role != "TARGET"].to_dict("records")
        rng.shuffle(replies)
        rows += g[g.role == "TARGET"].to_dict("records") + replies
    sheet = pd.DataFrame(rows)
    for c in ("decision", "in_scope", "note"):
        sheet[c] = ""
    return sheet[REAL_COLS]


def synthetic_sheet(all_splits: bool, seed: int) -> pd.DataFrame:
    s = pd.read_csv(ROOT / "scenario_labels.csv", dtype=str, keep_default_na=False)
    if not all_splits:
        s = s[s.split == "heldout"]
    s = s.assign(prio=s.split.map({"heldout": 0, "dev": 1}))
    order = s.scenario_id.tolist()
    random.Random(seed).shuffle(order)
    s = s.set_index("scenario_id").loc[order].reset_index().sort_values("prio", kind="stable")
    sheet = pd.DataFrame({"item_id": s.scenario_id,
                          "card": "datasets/annotations/scenario_cards.md  →  ## " + s.scenario_id,
                          "n_posts": s.n_posts})
    for c in ("pile_on", "recommended_action", "in_scope", "note"):
        sheet[c] = ""
    return sheet[SYN_COLS]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic-all", action="store_true", help="all 54 scenarios instead of the 16 held-out")
    ap.add_argument("--skip-real", action="store_true")
    ap.add_argument("--priority", action="store_true",
                    help="short real sheet (~59 items): all targets, positives, BORDERLINE + hard negatives")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if not args.skip_real:
        if not REAL_DATA.exists():
            print("real data.csv not found (shared privately): skipping the real-data sheets")
        else:
            items = real_items(args.priority)
            for r, seed in SEEDS.items():
                real_sheet(items, seed).to_csv(OUT / f"real_reviewer{r}.csv", index=False)
            sel = ("all 24 target posts, all 16 drafted positive replies, all 5 BORDERLINE replies, the 10 "
                   "'insult but not a pile-on' replies and 1 criticism reply per pile-on thread"
                   if args.priority else "the 90-row audit queue plus the target post of each thread in it")
            (OUT / "real_selection.json").write_text(json.dumps(
                {"mode": "priority" if args.priority else "queue", "n_items": len(items), "selection": sel,
                 "not_reviewed": f"the other {264 - len(items)} rows (all drafted negatives)"}, indent=2))
            print(f"real sheets: {len(items)} items ({(items.role == 'TARGET').sum()} target posts) "
                  f"in {items.thread.nunique()} threads  ->  results/review/real_reviewer{{1,2}}.csv  (PRIVATE)")
    for r, seed in SEEDS.items():
        sh = synthetic_sheet(args.synthetic_all, seed)
        sh.to_csv(OUT / f"synthetic_reviewer{r}.csv", index=False)
    print(f"synthetic sheets: {len(sh)} scenarios  ->  results/review/synthetic_reviewer{{1,2}}.csv")


if __name__ == "__main__":
    main()
