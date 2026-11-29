"""
Blind two-reviewer sheet for Member B's synthetic scenarios, held-out first. Contains NO designer labels
and NO model predictions: reviewers read the label-free scenario cards (datasets/annotations/scenario_cards.md).

    python evaluation/make_synthetic_review_queue.py   ->  results/synthetic_review_queue.csv
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
s = pd.read_csv(ROOT / "scenario_labels.csv", dtype=str, keep_default_na=False)
q = pd.DataFrame({
    "priority": s.split.map({"heldout": 1, "dev": 2}),
    "scenario_id": s.scenario_id,
    "card": "datasets/annotations/scenario_cards.md#" + s.scenario_id.str.lower(),
    "n_posts": s.n_posts,
})
for r in ("reviewer1", "reviewer2"):
    for c in ("name", "pile_on", "recommended_action", "in_scope", "note"):
        q[f"{r}_{c}"] = ""
for c in ("final_pile_on", "final_recommended_action", "final_in_scope", "explanation"):
    q[c] = ""
q = q.sort_values(["priority", "scenario_id"])
q.to_csv(ROOT / "results" / "synthetic_review_queue.csv", index=False)
print(q.priority.value_counts().to_dict())
