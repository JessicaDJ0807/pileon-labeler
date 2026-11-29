# Testing & evaluation: final summary (report-ready)

*Group 11, pile-on harassment labeler. Updated 2026-11-28 for Member A's v4 (`pileon-labeler/`, commit `2519c39`). Every number comes from a file listed in §10.*

**Status legend**
- **✅ verified:** recomputed or re-run by Member B.
- **◐ reported:** Member A's figure, checked arithmetically only.
- **⏳ future work.**

## 1. Data collection
- **Real development set (Member A).** 24 public Bluesky conversations, collected 2026-11-26/27.
  - Candidates came from the discovery script (search phrases such as "go say hi", "ratio", "this you"); targets were then chosen by hand. The set covers likely pile-ons on small accounts plus hard negatives.
  - Each target comes with a random sample (seed 0) of 10 replies/quotes.
  - API responses were recorded as fixtures; these were not shared with Member B.
- **Synthetic stress set (Member B).** 54 hand-written scenarios (508 posts) covering 10 policy categories and 28 stress conditions.
  - A 16-scenario **held-out split was frozen on 2026-11-28 before v4 existed**, and every held-out run is logged.
  - All posts are synthetic, with no real accounts.

## 2. Composition
| | Real development set | Synthetic set |
|---|---|---|
| Conversations | 24 (4 pile-on, 20 not) | 54 (21 Yes, 26 No, 7 Uncertain); held-out 16 (6 Yes, 8 No, 2 Uncertain) |
| Posts | 264 = 24 targets + 240 replies/quotes | 508 (452 interactions) |
| Positives | 4 targets + 16 replies (7.6% of rows) | scenario level; 36 attacking replies in held-out pile-ons |
| Typical size | ~235–263 strangers per pile-on thread | median 7 interactions |

**264 rows are not 264 independent samples:** they are 24 conversations, and all 16 positive replies sit in 4 of them.

## 3. Annotation and verification status
- **Real set: AI-drafted labels, human review not documented.** `ANNOTATION.md` still contains `[team: confirm]` / `[team: fill in]`.
- **Synthetic set: scenarios and intended labels written with AI assistance, not yet reviewed.**
- **Review sheets (no model predictions in either):**
  - `results/member_a_annotation_review_queue.csv` (90 rows): all 20 positives, all 7 BORDERLINE rows, 22 criticism and 13 third-party rows, plus sampled negatives;
  - `results/synthetic_review_queue.csv` (54 scenarios, held-out first).
- **Done 2026-11-29: one human reviewer**, confirming or changing AI suggestions. Agreement with the AI draft: 92% of conversations, 83% of replies, 94% of scenarios; 8 of 59 real and 1 of 16 synthetic labels changed. This is not inter-annotator agreement. A blind four-model LLM cross-check gave Fleiss' κ 0.64 / 0.39 / 0.81 (`docs/model_annotation_agreement.md`). Workflow: `docs/member_a_annotation_review.md`.

## 4. Evaluation design
- **Development set:** per-label metrics from Member A's replay runs (v3, v4 NLI, v4 Claude).
  - Member B recomputed every number from its counts (115 checks, all pass), rescoped each label to the rows that can carry it, and added Wilson 95% CIs.
  - **Limitation: v4's thresholds and rules were tuned on this data**, and some regexes match the exact wording of v3's misses. Its results are in-sample.
- **Independent held-out:** Member B converted each synthetic scenario into v4's replay-fixture format and ran the **unmodified v4 labeler** (local NLI, default thresholds).
  - Scoring: scenario level via `potential-pile-on` on the target post, and reply level via `pile-on-reply` against reply labels derived only from Member B's post annotations. Uncertain gold is excluded and counted.
  - Same scenarios as the frozen baselines; no tuning after seeing results.
  - Member A's own `test_policy_labeler.py`, replaying the same fixtures, gives identical predictions.

## 5. Performance

> **Update 2026-11-29: human-reviewed labels.**
> - **The review:** one reviewer confirmed or changed AI-suggested labels for 59 real posts and 16 held-out scenarios. Real labels changed: 8 of 59 (t03 became a pile-on; t04 became uncertain; one reply became not-an-attack). Synthetic: 1 of 16 (S042 became No).
> - **Re-scored, real set:**
>   - v4 NLI: posts 4/5, replies 9–10/17, 0–1 false positives;
>   - v4 Claude: 4/5, 13–14/17, 0–1;
>   - v3: 3/5, 3–4/17, 3–4.
> - **Re-scored, held-out:** v4 0/6 and 0/9; hostile-lexicon baseline 6/6 and 4/9; volume baseline 5/6 and 9/9.
> - **Where the ranges come from:** one row's prediction can't be deduced without `predictions.csv`.
> - Source: `results/review/rescored_with_reviewed_labels.json`. The tables below use the original draft labels.

**Development set (real, in-sample, ◐ reported + ✅ arithmetic):**

| Version | Post precision | Post recall | Reply precision | Reply recall (95% CI) | Overall P / R | FP |
|---|---|---|---|---|---|---|
| v3 (historical) | 3/3 | 3/4 | 4/7 | 4/16 (0.10–0.50) | 0.70 / 0.35 | 3 |
| **v4 local NLI (default)** | 4/4 | **4/4** (0.51–1.00) | 10/10 | **10/16** (0.39–0.82) | 1.00 / 0.70 | 0 |
| v4 Claude (opt-in, cached) | 4/4 | 4/4 | 14/14 | 14/16 (0.64–0.97) | 1.00 / 0.90 | 0 |

- **Confusion matrices, eligible rows only:**
  - v4 NLI, target posts: TP 4, FP 0, FN 0, TN 20.
  - v4 NLI, replies: TP 10, FP 0, FN 6, TN 224.
  - Claude, replies: TP 14, FP 0, FN 2, TN 224.
- **Accuracy is not a headline:** labeling nothing scores 0.924.

**Independent synthetic held-out (✅ run by Member B):**

| System | Pile-ons labeled | False alarms | Notes |
|---|---|---|---|
| **v4 local NLI** | **0/6** (95% CI 0.00–0.39) | **0/8** | 5 below the ≥10-interaction precheck; S008 sent to review (~6 attackers < 10). Replies: 0/36 and 0/85. |
| Hostile-lexicon baseline | 6/6 | 3/8 | fires on harsh criticism, single-account harassment, satire |
| Volume / distinct-author baselines | 5/6 | 8/8 | flag every busy thread |
| A2 prototype (`discovery.py`) | 1/6 | 0/8 | |
| v4 Claude | not run | | no cached answers; paid calls not authorized |

**Does v4 generalize to new scenarios?** Not to small swarms. By design it never labels a thread with fewer than 10 replies+quotes or ~10 attackers, and that excludes every independent pile-on we wrote. Its 0 false alarms on harsh criticism, single harassers and satire are a real strength. On unseen **large** swarms there is no evidence either way yet.

## 6. Main error patterns (details: `docs/independent_error_analysis.md`)
1. **Policy scope (held-out, ✅).** All 6 misses come from v4's precheck or attacker minimum. On dev, a pure dunk swarm (all "lol / 🤡") scores a 0% abuse share, because mockery only counts alongside direct attacks.
2. **Classifier (✅ component diagnostic).** v4's stage-2 classifier alone finds 20 of 43 directed attacks in held-out replies (precision 0.91).
   - It misses third-person mockery ("this man is a walking joke"), bare insults ("moron", "liar liar liar") and dismissals ("nobody cares, attention seeker").
3. **Real-data misses (◐; per-row inferred).**
   - v4 NLI misses 3 attacks and 3 dunks. Five positives match no v4 rule, so they are likely most of the 6 misses: handle or name mockery, a quote-dunk without an insult word, and sarcasm.
   - Claude misses 1 attack and 1 dunk.
4. **Near-misses on criticism (✅ text check).** 12 real negative replies match v4's hostile regexes (e.g. a reply calling the poster a "loser", a rude "shut up" about a food opinion). They stay unlabeled only because their threads are not pile-ons, so the 0 false positives depend on the thread gate.
5. **Strengths (◐ + ✅).** 0 errors on third-party targets, public-official backlash, viral threads and a brand complaint in the real set. On held-out: harsh criticism, single-account harassment and satire were correctly left unlabeled.

## 7. Limitations
- **Real set:**
  - n = 24 conversations with only 4 positives;
  - in-sample tuning, including rules written after seeing the misses and a public-figure allowlist containing a test-set MP;
  - AI-drafted, unreviewed labels;
  - candidates found with the labeler's own signals;
  - `review` routing is unscored;
  - the public-figure 50% rule is untested.
- **Synthetic set:**
  - unreviewed, AI-assisted labels;
  - small scenarios that mostly fall outside v4's scope;
  - fixture defaults for metadata we do not have (follower counts, account ages, no hidden replies, no author history), listed in `evaluation/run_member_a_v4.py`;
  - the held-out split has now been used once for v4.
- **Neither set** tests v4 on unseen large real swarms. Detection accuracy does not show harm reduction, and none is claimed.

## 8. Computational efficiency (never mix these rows)
| Measurement | Setting | Result | Status |
|---|---|---|---|
| v3 replay | Member A, 264 rows | mean 0.76 s/row, 557 MB, 0 API calls | ◐ historical |
| v4 NLI replay | Member A, 264 rows | mean 0.78 s/row, p95 5.4 s, 1,380 NLI items, 569 MB, 0 API calls (replay) | ◐ |
| Live API run | Member A, **first 40 rows only** | 5.7 calls/row, 230 KB/row, mean 1.8 s, p95 19.3 s, 788 MB | ◐ **not v4:** its detection results (1 FP, 0/4 replies) contradict v4's replay. Older code. |
| v4 Claude | Member A | 0 API requests (answers served from cache) | **no cost measured** |
| v4 NLI on our held-out | Member B, Apple M5 Pro, MPS, replay | model load 3.0–4.4 s (14.9 s in a fresh process), 16 scenarios in 5.1 s (70 NLI items), peak RSS 784 MB, 0 API calls | ✅ |
| Copy-paste check scaling | Member B, offline, same machine | **quadratic** (measured growth exponent 2.0): 0.8 s at 100, 4.7 s at 250, 76 s at 1,000, 20 min at 4,000 stranger interactions (generated text, single core, per thread, before any NLI). Real reply text: 2.9 s for 232 replies. | ✅ |

Live latency or API cost for v4 is **not** available. Claude latency figures are cache lookups and must not be compared with local NLI inference.

## 9. Next steps
1. **Two-person review** of both queues; record κ and changes in ANNOTATION.md; re-score.
2. **Fresh real held-out set:** ≥10 conversations collected after 2026-11-27, including control-feed threads, annotated blind before v4 runs. This is the only way to test generalization on large swarms.
3. **Team decision on scope:** are 3–9-account swarms pile-ons? If yes, the precheck and `min_attackers_to_label` need redesign, evaluated on new data.
4. Let mockery count without a direct-attack quota when many strangers mock. Give the classifier third-person references to the poster and the poster's handle/display name.
5. **Live cost run of the current v4** on all rows. Report model init vs. inference separately, CPU vs. MPS, and any measured Claude token cost (with authorization).
6. Replace pairwise copy-paste matching (e.g. MinHash) before running on viral threads.
7. **Intervention study** (`docs/intervention_study.md`): needed for any harm-reduction claim.

## 10. Sources
- **Real-data metrics:**
  - `member A/metrics.json` (v3);
  - `pileon-labeler/results/metrics.json`, `results/llm/metrics_llm.json` and `results/live_cost/metrics.json` (v4);
  - `results/member_a_metrics_verification.json`.
- **Held-out run:** `results/member_a_v4/`, including `A_v4_nli_heldout_summary.json`, `*_traces.jsonl`, `heldout_comparison.json`, `stage2_diagnostic_heldout.json` and `copy_cluster_benchmark.json`.
- **Logs and frozen settings:** `results/metrics/heldout_eval_log.jsonl`, `results/metrics/frozen_thresholds.json`.
- **Figures:** `results/figures/`, including `heldout_v4_vs_baselines.png`, `member_a_label_performance_reviewed.png` (reviewed labels; `member_a_label_performance.png` = original draft labels), `member_a_confusion_matrices.png`, `member_a_errors_by_case_type.png`, `member_a_class_balance.png` and `member_a_v4_copy_cluster_scaling.png`.
- **Detail:**
  - `docs/member_a_evaluation_audit.md`
  - `docs/independent_error_analysis.md`
  - `docs/evaluation_comparison.md`
  - `docs/member_a_annotation_review.md`
