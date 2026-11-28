# How data.csv was collected and labeled

The A3 spec asks teams that annotate their own ground truth to document the rubric and the
agreement rule. This file is that record. Items marked **[team: confirm]** describe the review
step and must match what the team actually did before submission.

## 1. Collection

1. **Candidate targets.** `tools/find_coordinated_harassment.py --discover` searched Bluesky for
   phrases used to send people at someone or to dunk ("main character", "go say hi", "ratio",
   "this you", ...) and scored the posts those replies pointed at. Two runs, 2026-11-26 and 27.
2. **Target selection (24 posts).** By hand, from the candidates, to cover both sides of the policy:
   - likely pile-ons on small accounts (fewer than ~5,000 followers, insults aimed at the poster);
   - hard negatives: posts the old script flagged but where replies attack a third party, answer a
     prompt ("tell 16-year-old you..."), or criticise a public official's policy;
   - viral posts that are supportive, funny or neutral; one brand post.
   The five A2 example cases were the starting point; Sean Woodcock and Kai Ryssdal are included.
3. **Replies (240).** `tools/make_annotation_sheet.py` took each target plus a random sample
   (seed 0) of 10 to 15 of its replies and quotes, and recorded every API response as a fixture so
   the evaluation can be replayed offline.

| | Rows | Positive |
|---|---|---|
| Target posts | 24 | 4 `potential-pile-on` |
| Replies / quotes | 240 | 16 `pile-on-reply` |
| **Total** | **264** | **20** |

## 2. Rubric

Annotators read the post text, the reply text and the parent post, and answer:

**Target post → `["potential-pile-on"]` when all hold:**
1. Many accounts outside the poster's network reply or quote within a short time.
2. A meaningful share of them personally attack or mock **the poster** (not the argument, not a
   person shown in a screenshot, not a politician being discussed).
3. The poster is not a public official or public figure being criticised for public conduct
   (those go to review, see below).

**Reply / quote → `["pile-on-reply"]` when:**
the parent is labeled `potential-pile-on` **and** the reply insults or mocks the poster personally
("dumbshit", "shut the fuck up", name-based mockery, quote-dunks broadcasting the post as bad).

**Everything else → `[]`**, including:
- criticism of the post or policy, even rude or profane ("you shouldn't sleep with your reports,
  are you kidding me");
- insults aimed at a third party (Trump, Poilievre, people in a screenshot);
- support, jokes, answers to a prompt, friends' banter;
- insults inside a thread that is not a pile-on (case type `participant_attack_no_pileon`):
  the reply label depends on the thread decision by design;
- replies with no text (image only, 8 rows).

**Review, not label:** heavy criticism of a public official with some abuse mixed in (the three
UK MPs, Kai Ryssdal) is annotated `[]` with case type `public_official_backlash` /
`public_figure_backlash`. This gives the A2 example cases the clear decision the A2 feedback asked
for (H3): Sean Woodcock and Kai Ryssdal → human review, no public label.

`case_type` records why a row got its label, so errors can be grouped
(`results/metrics.json` → `per_case_type`).

## 3. Process

1. **Draft.** Labels and case types were drafted with AI assistance (Claude), applying the rubric
   above row by row. Uncertain rows were marked `BORDERLINE` in `notes` (7 rows).
2. **Review.** **[team: confirm]** Team members reviewed every draft label, focusing on the
   BORDERLINE rows, and changed any they disagreed with.
3. **Agreement rule.** **[team: fill in, e.g. "two reviewers; disagreements discussed until
   consensus" or "single reviewer"]**
4. **Blind to the labeler.** Annotation used only the post texts; the labeler's predictions were not
   visible while labeling.

## 4. Known limitations of the data

- **Few positive targets (4).** One more or fewer hit moves target recall by 25 points.
- **Selection bias.** Positives come from a discovery script built on the same signals the labeler
  uses, and negatives were chosen as hard cases, so the set is not a random sample of Bluesky.
- **Same data for tuning and testing.** Thresholds v2 and v3 were chosen on this set; reported
  numbers are an upper bound. A fresh held-out set is the main next step.
- **AI-drafted labels.** Drafts can carry the drafter's bias; the human review step is what makes
  them ground truth.
