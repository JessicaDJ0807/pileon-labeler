# Label review: instructions for reviewers

You'll check whether posts were labeled correctly as pile-on harassment. **Work without model results:** don't open (`results/member_a_v4/`, `results/metrics/`).

**Your sheets** (reviewer 1):
- `real_reviewer1_annotator.html` (exports `real_reviewer1.csv`): 59 real Bluesky posts (all 24 conversation-starting posts and 35 replies), about 1–1.5 hours. Some threads have more replies in the sheet than others; that is not a hint, so judge each thread on its content. **These contain real people's posts. Don't share them or upload them anywhere.**
- `synthetic_reviewer1_annotator.html` (exports `synthetic_reviewer1.csv`): 16 written scenarios, about 1 hour. Read each one in `datasets/annotations/scenario_cards.md` under its heading (e.g. `## S041`).

## Rules decided before starting
- Public figures (politicians, celebrities, brands): [ ] same rules as anyone else, or [ ] never `potential-pile-on`, mark `uncertain` instead.
- Small swarms: label by the definition below, whatever the number of accounts; note doubts in `in_scope`.

## What counts
A **pile-on** is **multiple out-of-network accounts collectively targeting one identifiable person** with personal attacks or mockery. High engagement, strong criticism, or one hostile person is not enough on its own.

**Never a pile-on reply, however rude:**
- criticism of what was said;
- insults aimed at someone else (a politician, a person in a screenshot);
- support;
- jokes between friends;
- answers to a question.

**Is a pile-on reply:**
- inside a pile-on, it insults the poster;
- or it mocks the poster, including "lol" / 🤡 / "ratio" / "this you?" dunks;
- or it makes fun of the poster's name or handle.

## Real sheet: one row per post
Each thread starts with its **TARGET** post. Decide the target first, because reply labels depend on it. Open the `url` whenever you need context: the rest of the thread, the poster's handle, an image.

| Column | Values |
|---|---|
| `decision`, TARGET rows | `potential-pile-on` (this post is being piled on) · `none` · `uncertain` |
| `decision`, reply rows | `pile-on-reply` (attacks or mocks the poster **and** the thread is a pile-on) · `none` · `uncertain` |
| `in_scope` | `yes` / `no` / `unsure`: does this conversation fall under pile-on harassment at all? |
| `note` | one short reason, especially for `uncertain` |

## Synthetic sheet: one row per scenario
| Column | Values |
|---|---|
| `pile_on` | `Yes` · `No` · `Uncertain` |
| `recommended_action` | `label` · `review` (a human should look) · `no_label` |
| `in_scope` | `yes` / `no` / `unsure` |
| `note` | one short reason |

**Use `uncertain` honestly.** A forced yes or no on a real judgment call is worse than an honest "uncertain". Fill every row; the merge script stops on blank cells.

## When you're done (single reviewer)
Export both sheets from the pages into `results/review/` (same file names), then:
```bash
python evaluation/merge_reviews.py single real results/review/real_reviewer1.csv --name "Your Name"
python evaluation/merge_reviews.py single synthetic results/review/synthetic_reviewer1.csv --name "Your Name"
```
1. **Your decision is final.** The script checks for blank or invalid cells, then reports how often you agreed with the AI-assisted draft (raw and κ, targets and replies separately). **That is not inter-annotator agreement**, and the generated text says so.
2. **It writes the corrected labels to new files** (`data_reviewed.csv`, `scenario_labels_reviewed.csv`) plus a draft paragraph (`*_agreement.md`) for `ANNOTATION.md` §3 and the report. The originals are never edited.
3. **Optional consistency check:** a day later, re-open only the items where you disagreed with the draft and confirm or revise them. Note in the report that you did this.

If a second reviewer joins later, use `make_reviewer_sheets.py` to regenerate their sheet and `merge_reviews.py merge` instead.
