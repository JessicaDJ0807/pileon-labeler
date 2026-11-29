# Member A vs. Member B evaluations: how they fit together

*Updated 2026-11-28 for Member A's v4 (`pileon-labeler/`, commit `2519c39`).*

The two evaluations answer **different questions** and must **never be merged into one headline number**. Member B's baseline results are not Member A's labeler performance. Member A's development-set numbers are not evidence of generalization.

| Aspect | Member A's real set (`member A/data.csv` = `pileon-labeler/data.csv`) | Member B's synthetic set (`data.csv`, `evaluation/`) |
|---|---|---|
| Data | 264 **real** public Bluesky posts: 24 conversations, each 1 target + 10 sampled replies | 508 **synthetic** posts in 54 hand-written scenarios |
| Unit | post URL; two labels (target / reply) | conversation scenario (primary); reply level (secondary) |
| Role | **development set**: v4 rules and thresholds were chosen on it | **independent stress test**: 16-scenario held-out split frozen before v4 existed |
| Typical case | ~235–263 strangers per positive thread | median 7 interactions per scenario |
| Ground truth | AI-drafted; human review **not documented** | written with AI assistance; human review (1 reviewer) **pending** |
| `review` class | none | explicit `Uncertain` gold; `review` predictions handled separately |
| Systems evaluated | v3, v4 NLI, v4 Claude (Member A's runs, replay) | **v4 NLI (run by Member B with the real labeler)**, 3 baselines, A2 prototype |

## 1. Results side by side (never pooled)

**Development set (Member A's real data; in-sample; verified arithmetically, not re-run):**

| Version | Post recall | Reply recall | Reply precision | Overall precision | Overall recall | FP |
|---|---|---|---|---|---|---|
| v3 (historical) | 3/4 = 75% | 4/16 = 25% | 4/7 = 57% | 7/10 = 70% | 7/20 = 35% | 3 |
| **v4 local NLI** | 4/4 = 100% | 10/16 = 62.5% | 10/10 | 14/14 = 100% | 14/20 = 70% | 0 |
| v4 Claude (cached answers) | 4/4 = 100% | 14/16 = 87.5% | 14/14 | 18/18 = 100% | 18/20 = 90% | 0 |

Source: `results/member_a_metrics_verification.json` (115 consistency checks pass). Overall = any label, all 264 rows.

**Independent synthetic held-out set (14 decided scenarios: 6 pile-on, 8 not; 2 Uncertain excluded; same scenarios for every system):**

| System | TP | FP | FN | TN | Recall | FPR |
|---|---|---|---|---|---|---|
| **Member A v4, local NLI (real labeler)** | 0 | 0 | 6 | 8 | **0/6** | **0/8** |
| Baseline: volume (tuned on dev) | 5 | 8 | 1 | 0 | 5/6 | 8/8 |
| Baseline: distinct authors | 5 | 8 | 1 | 0 | 5/6 | 8/8 |
| Baseline: hostile lexicon | 6 | 3 | 0 | 5 | 6/6 | 3/8 |
| A2 prototype (`discovery.py`, offline) | 1 | 0 | 5 | 8 | 1/6 | 0/8 |
| v4 Claude | not run | | | | | |

`review` counts as "no label" here: v4 sent S008 to review, and the A2 prototype sent S001. Sources: `results/member_a_v4/heldout_comparison.json`, `results/figures/heldout_v4_vs_baselines.png`.
- **v4 Claude was not run on held-out.** That needs either Claude answers cached for these scenarios (none exist) or paid API calls, which were not authorized.
- **Reading the table:**
  - v4 is the most conservative system: it never fires on small threads, so no false alarms and no detections.
  - The hostile-lexicon baseline catches every small swarm but also fires on harsh criticism (S020), single-account harassment (S037) and satire (S043).
  - Neither result transfers to large real swarms.

## 2. Coverage: what each set tests that the other doesn't

| Member B category / stress tag | In Member A's real set? | v4 on Member B's held-out |
|---|---|---|
| Small swarms (3–9 accounts) | ✘ excluded by design | 5 of 6 pile-ons; all stopped at the ≥10 precheck |
| Public figure **pile-on** (positive) | ✘ rubric forbids it | S008: 60% abuse share, but ~6 attackers < 10, so sent to review |
| Third-person mockery of the poster | ~ a few quote-dunks | S011, S003: precheck; the classifier labels most of them critique, neutral or third-party |
| Sockpuppet-like accounts | ✘ | S052: precheck; account-age metadata not represented |
| C04 single-account harassment | ✘ | S037: TN (correct) |
| Harsh legitimate criticism | ✔ (critique replies) | S020, S028, S041: TN (correct) |
| Satire / friends' banter | ~ | S043: TN (correct) |
| Pure dunk swarm (only "lol / 🤡 / ratio") | ~ 4 dunk replies | dev S002: all 10 classified as mockery, abuse share counted as 0%, so not directed |
| @mention swarms, nested replies | ✘ 0 mentions | ✘ none in held-out (mentions are not interactions in v4's API calls) |
| Non-political positives (hobby, work) | ✘ all 4 positives are political | S001 (baking), S006 (nurse) |

Member A's set covers what ours lacks: **real** third-party targets (7 threads), real public-official backlash (4), real viral threads (6) and a brand complaint. v4 had 0 errors on all of them.

## 3. The policy question the held-out run makes concrete
v4 never labels a thread with fewer than 10 replies+quotes, or one with fewer than ~10 estimated attackers. Of our 21 synthetic positives, only 4 have ≥10 interactions, so **v4 cannot label ~17 of them by design**.

The team must decide whether a swarm of 3–9 accounts is a pile-on. (A2 definition: "multiple accounts". v4: "~5 attackers is an argument, not a swarm".)
- **If no:** state the ≥10 scope in the report, and re-label small synthetic swarms as out of scope **through human review, not to match predictions**.
- **If yes:** the precheck and `min_attackers_to_label` are a measured recall limitation (0/6 held-out), and lowering them needs a **new** held-out set to evaluate. The current one has now been used.

## 4. Integration status
- ✅ **Done:** `evaluation/run_member_a_v4.py` converts scenarios into v4's fixture format and runs the unmodified labeler in replay mode. It also writes a Member-A-format CSV, and Member A's own `test_policy_labeler.py` gives identical predictions on it. Fixture assumptions are listed in the script and in each output JSON.
- ⏳ **Still missing (real data):**
  - a **fresh real held-out set**: ≥10 conversations collected after 2026-11-27, including control-feed threads (`src/collect_data.py --control-feed`), annotated blind by two reviewers **before** v4 runs on them;
  - Member A's real-data `fixtures/` and `predictions.csv`, to reproduce the development-set numbers.

## 5. How to report both in the final report
- **Development set (real, n = 24 conversations, in-sample):** v4 local NLI labels 4/4 pile-on posts and 10/16 attacking replies with 0 false positives. These rules and thresholds were tuned on the same data.
- **Independent held-out (synthetic, n = 14 scenarios):** v4 labels 0/6 small pile-ons and 0/8 non-pile-ons. Every miss is the ≥10-interaction / ≥10-attacker scope, and stage 2 alone finds 20 of 43 directed attacks.
- **One linking sentence:** v4 is precise on large real swarms it was tuned on, but its scope excludes small swarms entirely, and it has not yet been tested on unseen large swarms.
