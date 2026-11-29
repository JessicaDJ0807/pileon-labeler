# Human review of Member A's ground truth: workflow

**Status (2026-11-29): NOT STARTED. Revised plan: one reviewer (Member B)** using the local annotation pages and `merge_reviews.py single`; see `docs/reviewer_instructions.md`. The two-reviewer workflow below still applies if a second person joins. No reviewer decisions exist. Member A's `ANNOTATION.md` (identical in `pileon-labeler/`) still has the `[team: confirm]` / `[team: fill in]` placeholders. Do not cite agreement numbers until this is done.

**Independence rule:** reviewers never see model predictions. Neither queue contains predictions, and `review_reason` describes only the text or annotation (e.g. "BORDERLINE", "critique inside a pile-on thread"), never where a model erred.

Why it's needed: `member A/data.csv` labels were drafted with AI assistance, and ANNOTATION.md §3 still has the placeholders `[team: confirm]` and `[team: fill in …]`.

**Ready-to-use tools (2026-11-29):** `python evaluation/make_reviewer_sheets.py` writes blind sheets to `results/review/` (real: 94 items = the 90-row queue plus the 4 missing thread targets; synthetic: the 16 held-out scenarios). The sheets hide the draft label, case type, notes, priority and review reason. `python evaluation/merge_reviews.py merge|finalize …` computes agreement and writes the adjudication sheet and corrected-label files. Reviewer-facing instructions: `docs/reviewer_instructions.md`.

## Rubric (consistent with Assignment 2)
A **pile-on** requires multiple accounts collectively targeting one identifiable person with abusive behaviour. High engagement, strong criticism, or individual hostility alone does not establish a pile-on.
- `potential-pile-on` (target post): many out-of-network accounts within a short time, **and** a meaningful share personally attack or mock **the poster** (not the argument, not a third party).
- `pile-on-reply`: the parent is a pile-on **and** the reply insults or mocks the poster personally.
- `[]`: criticism (even rude), third-party insults, support, jokes, prompt answers, no-text replies, and insults in threads that are not pile-ons.
- **Public figures.** The team must decide this once, before reviewing. Our A2 guidelines apply the same rules to public figures; Member A's rubric sends them to review. Record the decision at the top of the sheet.
- `in_scope` records whether the *conversation* falls under the harm definition at all (Yes / No / Unsure). It is separate from the label.

## Queue: `results/member_a_annotation_review_queue.csv` (90 rows)

| Priority | Rows | What |
|---|---|---|
| 1 | 20 | every positive label (4 targets + 16 replies) |
| 2 | 47 | BORDERLINE, `participant_attack_no_pileon`, public figure/official threads, critique inside pile-on threads (criticism vs. attack boundary), third-party rows written in 2nd person, handle-dependent positives, targets justified by behavioural signals |
| 3 | 23 | representative negatives: up to 2 per case type, seed 5342 |

Template columns: `example_id`, `url`, `original_label`, `text`, `parent_text`, `original_notes`, `review_reason`, `reviewer1_name`, `reviewer1_decision`, `reviewer1_in_scope`, `reviewer2_name`, `reviewer2_decision`, `reviewer2_in_scope`, `final_adjudicated_decision`, `final_in_scope`, `explanation`.
Decision values: `potential-pile-on`, `pile-on-reply`, `[]`, `uncertain`.

Coverage of the real-data queue: all 20 positives, all 7 BORDERLINE rows, 22 criticism rows and 13 third-party rows (the boundary negatives), plus sampled other negatives.

## Queue 2: Member B's synthetic scenarios, `results/synthetic_review_queue.csv` (54 scenarios)

| Priority | Scenarios | What |
|---|---|---|
| 1 | 16 | the frozen held-out scenarios (the independent test set for v4) |
| 2 | 38 | dev scenarios |

- **What reviewers read:** the label-free scenario cards in `datasets/annotations/scenario_cards.md`.
- **What they record per reviewer:** `pile_on` (Yes / No / Uncertain), `recommended_action` (label / review / no_label), `in_scope`, and a note.
- **What is hidden:** designer labels and v4 predictions are **not** in the sheet. The older per-annotator files `datasets/annotations/queue_annotator1.csv` / `queue_annotator2.csv` hold the same blind task.
- **After review:** compute κ per split. If a final label differs from the designer label, record it in a **new** labels file and re-score every system. Never edit `datasets/held_out/` in place.

## Steps (~2–3 hours for the real queue, ~1 hour for the 16 held-out scenarios)
1. **Make two copies** of the queue: `…_reviewer1.csv` and `…_reviewer2.csv`. Hide the `original_label` and `original_notes` columns in the spreadsheet before starting, because the drafted label anchors reviewers. Open the URL when context is needed (e.g. the handle for name-mockery).
2. **Review independently.** Reviewer 1 fills the `reviewer1_*` columns and Reviewer 2 the `reviewer2_*` columns. Don't discuss until both are done. Decide target posts first, since reply labels depend on them.
3. **Merge and compute agreement.** Copy both reviewers' columns into one sheet. Report raw agreement and Cohen's κ separately for targets and replies, plus agreement with the AI draft. `evaluation/metrics.py: cohen_kappa` does the κ calculation.
4. **Adjudicate.** Where the reviewers agree, that is the final decision. Where they disagree, a third member decides after reading both explanations. If there is still no consensus, the final decision is `uncertain`. Write one sentence in `explanation`.
5. **Record what actually happened** in ANNOTATION.md §3: reviewer names, number of rows each reviewed, the agreement rule, κ, the number of labels changed from the draft, and that priority-3 rows were a sample (the other ~174 negatives were **not** re-reviewed).
6. **Re-score.** If any final label differs from the draft, Member A reruns `python test_policy_labeler.py <updated data.csv> --mode replay`. Report both the original and the corrected metrics. Don't edit `member A/data.csv` in place; save it as a new version.

## Never
- Fill in reviewer columns for someone else, or invent κ.
- Change labels after looking at the labeler's predictions for those rows (`results/member_a_v4/*traces*`, `results/metrics/*predictions*`). Reviewers should not open those files before adjudication is finished.
- Describe the priority-3 sample as "all labels reviewed".
