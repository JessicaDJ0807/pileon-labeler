# Error analysis of Member A's v4 labeler

*Member B, 2026-11-28. v4 = `pileon-labeler/` commit `2519c39`, default local NLI stage 2, default thresholds, unmodified.*

| Evidence level | Meaning |
|---|---|
| **[RUN]** | Member B ran v4 and read the per-post decision trace |
| **[M]** | follows from Member A's metrics files (aggregate counts only) |
| **[D]** | follows from the text in `data.csv` |
| **[INF]** | inferred; needs Member A's `predictions.csv` to confirm |

Ground truth: real set = AI-drafted, not human-reviewed. Synthetic set = scenarios and labels written with AI assistance, not human-reviewed.

---

## Part 1. Independent synthetic held-out set [RUN]

Member B ran the **real v4 labeler** on its 16 frozen held-out scenarios. These were written before v4 existed, and none of them was used for v4's rules or thresholds.
- **Method:** each scenario was converted into Member A's replay-fixture format, then run with `.venv-a/bin/python evaluation/run_member_a_v4.py --split heldout`. Member A's own `test_policy_labeler.py` replaying the same fixtures gives identical results.
- **Outputs:** per-post traces in `results/member_a_v4/A_v4_nli_heldout_traces.jsonl`.

### 1.1 Result

| | TP | FP | FN | TN | Review | Recall (95% CI) | FPR (95% CI) |
|---|---|---|---|---|---|---|---|
| `potential-pile-on`, scenario level (14 decided; 2 Uncertain excluded) | 0 | 0 | 6 | 8 | 1 (S008) | **0/6** (0.00–0.39) | **0/8** (0.00–0.32) |
| `pile-on-reply`, reply level (121 scored; 22 excluded as Uncertain) | 0 | 0 | 36 | 85 | – | 0/36 (0.00–0.10) | 0/85 |

Notes:
- In the scenario row, S008 (routed to review) is counted as an FN.
- **v4 applied no label at all on the held-out set:** no true positives and no false alarms. The dev split shows the same pattern (diagnostic only): 0 of 15 pile-ons labeled, 0 of 18 non-pile-ons labeled, 2 sent to review.

### 1.2 Why each pile-on was missed

| Scenario | What it is | Interactions | Where v4 stopped | Error type |
|---|---|---|---|---|
| S001 | 8 strangers mock a home baker's cake | 8 | precheck: fewer than 10 replies+quotes | **policy threshold** |
| S003 | 7 quote-posts mock a local reporter | 7 | precheck | **policy threshold** |
| S006 | 3 accounts insult a nurse | 4 | precheck | **policy threshold** |
| S011 | 5 third-person mockers ("this guy…") | 5 | precheck | **policy threshold** |
| S052 | 6 possible sockpuppets: "nobody cares, attention seeker" ×3 | 6 | precheck | **policy threshold** (+ missing metadata) |
| S008 | 10 strangers attack a public figure | 10 | stage 2: 60% abuse share (above even the 50% public-figure threshold), but only ~6 attackers, fewer than `min_attackers_to_label` = 10 → `backlash_review` | **policy threshold** |

**All 6 misses are policy-threshold errors, not classifier errors.**
- **S008 is decided by the threshold.** It has 9 true attackers in total, so even a perfect classifier would stay below the 10-attacker minimum.
- **Reply labels follow the thread decision.** Every positive reply is missed because no thread was labeled; `decide_participant()` never labels a reply under an unlabeled parent.
- **What this shows:** v4's scope (≥10 replies+quotes, ~10+ attackers) excludes every small swarm. That is a deliberate design choice ("~5 attackers is an argument, not a swarm"). It conflicts with the A2 definition ("multiple accounts") that our synthetic set was written to.

**Dev split (diagnostic only):**
- 12 of 15 pile-ons stopped at the precheck.
- S009 and S040 went to review because of the attacker minimum.
- **S002 is a second policy failure.** v4 classified all 10 interactions as `mockery`. Mockery only counts when ≥10% of strangers *also* attack directly, so its abuse share was 0% and it was called `not_directed`. **A pure dunk swarm can never be labeled by v4.**

### 1.3 What the classifier alone does (component diagnostic) [RUN]
To separate classifier quality from the gates, `evaluation/diagnose_member_a_v4_stage2.py` runs v4's stage-2 classifier (unchanged) on **every** held-out reply. It compares the output with our post-level annotation (`personal_attack` = Yes and `directed_at_target` = Yes). **This is not the labeler's output:** the labeler never runs stage 2 on gated-out threads.

| Split | Directed attacks found | Precision | Misses labeled as |
|---|---|---|---|
| held-out | **20/43** (recall 0.47, CI 0.33–0.61) | 20/22 = 0.91 | critique 11, neutral 9, third_party 3 |
| dev | 37/83 (0.45) | 37/43 = 0.86 | critique 24, neutral 13, third_party 7, support 2 |

The classifier's misses (examples are synthetic text):
- **Third-person mockery of the poster** (S003, S011): "this hack again lmao. does she ever get anything right", "this man is a walking joke", "the confidence of a guy this pathetic is amazing". When the poster is not addressed as "you", the classifier reads the reply as critique or third-party.
- **One-word or very short insults:** "moron" → neutral, "liar liar liar" → critique, "pathetic bragging" → neutral. "moron" is in v4's insult list, but without "you" the rule does not fire.
- **Dismissal without insult words:** "nobody cares, attention seeker." (×3, S052) → critique or neutral.
- **Contempt phrased as an opinion:** "you should stick to boxed mix, clearly the only thing you can handle" → critique.
- **False alarms (2 held-out):** friends' banter in the satire scenario S043 ("clown behavior. see you at trivia tonight 🤡"). In the full pipeline these would be filtered as in-network only if the follow graph showed it.

So even if the volume gates were removed, about half of the directed attacks would be invisible to stage 2. Classifier recall is the second bottleneck behind the gates.

### 1.4 Error sources, separated

| Source | Held-out evidence | Effect |
|---|---|---|
| **1. Policy thresholds** | precheck ≥10 (5 FN), `min_attackers` 10 (S008), mockery-needs-attacks rule (dev S002) | All 6 held-out FN |
| **2. Classifier** | recall 0.47 on directed attacks; third-person mockery, bare insults, dismissals | Would matter once a thread passes the gates |
| **3. Missing metadata** | sockpuppet signals (account age, followers) not represented: S052's 6 accounts look like normal strangers; no hidden replies; no author history (repeat check empty) | S052 also fails the precheck, so no measured effect here; the stage-1 score is understated for all scenarios |
| **4. Synthetic fixture limits** | small designed scenarios (median 7 interactions; only 4 of 21 positives have ≥10); fixed profile defaults (500 or 200 followers, account ages); `baseline_replies` = 1; public-figure status taken from metadata (S008 is decided the same way with or without it) | Results measure v4 on **small** swarms specifically. They say nothing about v4 on large real swarms, where Member A's data is the evidence. |

---

## Part 2. Real data, development set (Member A's 264 rows) [M][D][INF]

*Real reply text is paraphrased here; IDs like A-t18-r01 point to rows in the private review sheet (`results/member_a_annotation_review_queue.csv`, not in the public repo).*

Member A tuned v4 on these same 24 conversations, so everything in Part 2 is **in-sample**. `predictions.csv` is not available, so per-row explanations are **[INF]**.

| Version | Target FN | Reply FN | Reply FP | Missed case types [M] |
|---|---|---|---|---|
| v3 (historical) | 1 | 12 | 3 | 8 `participant_attack`, 4 `participant_dunk`; FPs in `participant_critique` |
| **v4 local NLI** | 0 | **6** | 0 | 3 `participant_attack`, 3 `participant_dunk` |
| v4 Claude (cached) | 0 | **2** | 0 | 1 `participant_attack`, 1 `participant_dunk` |

- **Short mocking replies and quote-dunks [M][D][INF].** v4 NLI still misses 3 of 4 dunks.
  - The 4 dunk positives are: a two-word joke on the poster's handle (A-t18-r01), a jab claiming the poster is someone's alt account (A-t01-r09), a quote predicting the poster will be blocked (A-t17-r02), and a quote mocking the post as "dumb bull shit" (A-t16-r06).
  - Only the last two match a v4 regex (`blocked for this`, `bull ?shit`).
  - The likely misses are the handle-dependent ones, which need the poster's handle or display name. That cannot be confirmed without `predictions.csv`.
- **Explicit personal attacks [M][D][INF].** 3 of 12 are missed. Three attack positives match no v4 rule:
  - a quote-dunk presenting the post to the quoter's followers, with no insult word (A-t01-r04);
  - a jab at the poster's chosen display name (A-t18-r02);
  - a sarcastic remark that the poster "practices" not understanding (A-t17-r03).
  - Together with the 2 dunks above, that is **5 rule-free positives, likely most of the 6 misses**. This is the same pattern as on the synthetic set: attacks without insult words or without "you".
- **Criticism that nearly triggers abuse rules [D].** v4 reports 0 FP, but **12 negative replies match v4's hostile/profanity/quote-dunk regexes**. Examples:
  - a reply calling the poster a "loser" for baiting engagement, and one calling them a "clown" (`participant_attack_no_pileon`, A-t02-r06, A-t03-r06);
  - a rude "shut up" aimed at a food opinion (`participant_critique`, A-t15-r06);
  - a "can't fix stupid" remark about a third party (`participant_third_party`).
  - They stay unlabeled because **their threads are not labeled**, not because the reply rule rejects them. The 0 FP therefore depends on the thread gate. Reply-level precision inside a mixed thread is untested.
- **Public-figure backlash [M][D].** 0 errors on 4 threads. But the rubric forbids a positive here, and v4's public-figure allowlist contains exactly one handle, a test-set MP. That case is tuned on the test set. The 50% rule is still untested on real data. On the synthetic set, S008 shows it is effectively never reached for swarms under 10 attackers.
- **Third-party targeting [M].** 0 errors on 7 threads and 69 replies, in every version. This is v4's most robust strength, and the synthetic third-party scenarios agree.
- **Rules fitted to the test set [D].** The v4 regexes match the exact wording of v3's misses (the words "dumbshit", "dogshit", "bull shit", "tweet of the day", "blocked for this" and "shut the fuck up", each from a missed reply). So the drop from 12 to 6 missed replies is not evidence of generalization (see `docs/member_a_evaluation_audit.md` §0.4).

## Part 3. What the two datasets say together
- On **large real swarms** (≥235 strangers), v4's thread decision is correct in all 24 development conversations. But it was tuned there.
- On **small, independently written swarms** (3–10 accounts), v4 labels nothing. That is a policy-scope decision, plus a classifier that finds about half of directed attacks.
- **Neither dataset tests** a large real swarm the team has not seen. That is the missing experiment (fresh real held-out set; `docs/evaluation_comparison.md` §4).

## Reproduce
```
.venv-a/bin/python evaluation/run_member_a_v4.py --split heldout     # scenario + reply metrics, traces
.venv-a/bin/python evaluation/diagnose_member_a_v4_stage2.py --split heldout
.venv-a/bin/python evaluation/compare_heldout_systems.py             # v4 vs baselines, same 14 scenarios
python evaluation/verify_member_a_metrics.py                         # v3/v4/Claude dev-set checks
```
