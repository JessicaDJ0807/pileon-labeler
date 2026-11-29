# Member A labeler: error analysis (superseded)

**The current error analysis is [`docs/independent_error_analysis.md`](independent_error_analysis.md).** It covers v4, the current labeler:
- v4 on the development set (Member A's 264 rows);
- v4 run by Member B on the independent synthetic held-out set.

This page keeps only the **v3 history**, so earlier statements can be traced. Do not cite these v3 numbers as the current labeler's performance.

## v3 (first hand-off, `member A/metrics.json`), development set, historical

| Label | Rows | TP | FP | FN | TN | Precision | Recall |
|---|---|---|---|---|---|---|---|
| `potential-pile-on` | 24 targets | 3 | 0 | 1 | 20 | 3/3 | 3/4 |
| `pile-on-reply` | 240 replies | 4 | 3 | 12 | 221 | 4/7 | 4/16 |

Main v3 findings, and what v4 changed:
- **Reply misses.** v3 missed 8 of 12 personal attacks and 4 of 4 dunks. v4 misses 3 and 3; v4 Claude misses 1 and 1.
- **Cascade.** v3's one missed target meant 3–5 of its 12 reply misses were inherited, since reply labels require a labeled parent (now confirmed in v4's code). v4 misses no target, so no reply miss is inherited.
- **False positives.** v3's 3 reply FPs were all `participant_critique`. v4 reports 0.
- **Still true for every version:**
  - per-label TN includes rows that cannot carry the label (inflated accuracy);
  - accuracy is close to the label-nothing baseline (0.924);
  - the 264 rows are only 24 independent conversations;
  - thresholds were tuned on the same data.

Verification of all three versions: `results/member_a_metrics_verification.json` (115 checks, all pass).
