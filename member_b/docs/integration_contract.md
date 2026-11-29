# Integration contract: Member A's labeler ↔ Member B's evaluation

**Status:** proposed by Member B (2026-11-28). Member A should confirm or amend. Until then these are **documented assumptions**; nothing here constrains Member A's internal design.

## 1. Unit and label semantics

| Thing | Value |
|---|---|
| Primary unit | **Scenario** = one target + interactions in one observation window (`scenario_id`) |
| Scenario output | `pile_on` (apply "Potential pile-on activity" label) · `not_pile_on` · `review` (abstain; send to a human) |
| Optional post output | per-`post_id` list of label strings. `potential-pile-on` / `pile-on-participant` means *this interaction is part of a pile-on against the target* |
| Optional score | float, higher = more pile-on-like (used for threshold-sensitivity plots, not required) |

`review` is a first-class answer, **not** an error. It is reported separately (coverage) and under three policies (excluded / counted positive / counted negative).
A crash, timeout or `None` is a **missing** prediction: it is counted as an error, never as `not_pile_on`.

## 2. Inputs the labeler receives

One dict per scenario, built by `evaluation/labeler_adapter.scenario_records()`:

```python
{"scenario_id": "S001",
 "target_id": "syn:user:S001:T",
 "posts": [  # sorted by timestamp; unknown timestamps last
   {"scenario_id", "post_id", "target_id", "author_id", "timestamp", "text", "reply_to_id",
    "interaction_type",               # root | reply | quote | mention | context
    "quoted_post_id", "author_relationship_to_target",   # mutual/follower/following/none/self/unknown
    "source", "post_url", "parent_text", "collection_method", "observed_at"}, ...]}
```

Ground truth and annotation columns (`ground_truth`, `personal_attack`, `directed_at_target`, `category`, `bucket`, `stress_tags`, `annotation_notes`, `label_source`, `split`, `group_id`) are **stripped** before the labeler sees anything (enforced by a test).
Fields can be empty: `author_id` (deleted account), `timestamp`, `text` (deleted root) and `parent_text`. `author_relationship_to_target = unknown` means *not known*, not "stranger".

## 3. Accepted entry points in `policy_proposal_labeler.py`

The adapter (`evaluation/labeler_adapter.load_member_a`) tries these in order:

| # | Shape | Example |
|---|---|---|
| A (preferred) | module function `predict_scenario(posts: list[dict]) -> str \| dict` | `return {"label": "pile_on", "score": 0.83, "post_labels": {...}}` |
| B | any class with `.predict_scenario(posts)`; constructed with `--predictor-kwargs '{"...": ...}'` | `PolicyProposalLabeler(model="...")` |
| C | starter-code style `moderate_post(post: dict) -> list[str]` (function or method), called once per post; aggregated with `--aggregate any` (any post labeled) or `root` (root post labeled) | `return ["potential-pile-on"]` |

If Member A's real entry point differs (e.g. `moderate_post(url)` that fetches from Bluesky), add one branch to `load_member_a`; the evaluation code itself does not change. A labeler that needs live network access will show up in the benchmark's `network_calls` column.

**Batch alternative:** write `scenario_id,label[,score]` to a CSV and run
`python evaluation/evaluate.py --predictions preds.csv --run-name member_a_batch --split heldout`.

## 4. How to run Member A's labeler against the data

```bash
python evaluation/evaluate.py --predictor member_a --split dev        # iterate freely
python evaluation/evaluate.py --suite                                 # includes member_a automatically
python evaluation/benchmark.py --all                                  # latency / memory / network
python evaluation/error_analysis.py --run member_a --split heldout
```

## 5. Rules for using the data (leakage)

- **Tune on `datasets/for_member_a/data_dev_labeled.csv` only.** The held-out file in that folder has its labels blanked.
- Root `data.csv` contains held-out labels because the spec requires it. **Do not** read held-out labels or run held-out evaluation while tuning. Every held-out run is logged in `results/metrics/heldout_eval_log.jsonl`.
- When Member A declares the labeler final, Member B runs the held-out evaluation **once** and reports it as is. Later changes are reported as new versions with their own run names.
