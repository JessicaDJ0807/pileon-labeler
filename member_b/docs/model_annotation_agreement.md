# Model-vs-model annotation agreement (aggregate)

Several Claude models annotated the review items **blind**: rubric + post text only, with no draft labels, notes, suggestions or model results. **This is LLM agreement from one vendor, not inter-annotator agreement between people.** Models can share blind spots, so agreement is weak evidence of correctness; disagreement is a strong signal that an item is hard. Per-item votes for the real data are private (`results/review/real_model_agreement.csv`).

## Real data (59 items)
Models: fable, haiku, opus, sonnet

| Group | n | Fleiss κ (all labels) | Fleiss κ (positive vs not) | unanimous / majority / split | majority = draft |
|---|---|---|---|---|---|
| target posts | 24 | 0.639 | 0.6 | 18 / 1 / 5 | 95% |
| replies/quotes | 35 | 0.3944 | 0.4636 | 13 / 8 / 14 | 86% |

- Items not unanimous: 28. Items where the model majority differs from the original draft: 4.

## Synthetic held-out (16 scenarios)
Models: fable, haiku, opus, sonnet

| Group | n | Fleiss κ (all labels) | Fleiss κ (positive vs not) | unanimous / majority / split | majority = draft |
|---|---|---|---|---|---|
| scenarios | 16 | 0.8059 | 0.8346 | 13 / 1 / 2 | 93% |

- Items not unanimous: 3. Items where the model majority differs from the original draft: 1.
