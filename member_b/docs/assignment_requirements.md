# Assignment 3: Requirements for Member B (Data, Testing & Evaluation)

Sources:
- `Fall 2026_CS 5342 Assignment 3_ Automated moderator (Bluesky Labeler).pdf` (the spec; it is authoritative)
- `Group 11_Assignment 2.pdf` (A2 grading feedback, 87.2/100)

Status legend: ✅ done · 🟡 infrastructure done, needs human/Member A input · ⬜ not started

**Statuses updated 2026-11-28**, after Member A's v4 hand-off (`pileon-labeler/`) and Member B's independent held-out run. Remaining open items are listed in §4.

## 1. What the spec requires (verbatim-anchored)

| # | Requirement (spec wording) | Where in spec | Member B deliverable | Status |
|---|---|---|---|---|
| R1 | "test on a reasonably large number of posts (e.g., somewhere in the ballpark of ~150 posts)" | Part 2 ¶1 | `data.csv` with ≥150 rows **and** a reported count of independent scenarios | ✅ (synthetic) |
| R2 | Posts may be "real posts online or synthetic posts" | Part 2 ¶1 | `source` column on every row; never mix up real and synthetic | ✅ |
| R3 | "be strategic on the makeup… stress-test… edge cases that could 'break' it… diverse set" | Part 2 ¶1 | Category-stratified dataset + stress-test matrix (`docs/annotation_guidelines.md` §5) | ✅ |
| R4 | "you need ground truth labels… document how you did it (e.g. rubric for the annotators and if 100% consensus is needed)" | Part 2 ¶1 | Rubric, two-annotator workflow, adjudication rule, agreement stats | 🟡 rubric, tooling and two blind review sheets ready (`results/member_a_annotation_review_queue.csv`, `results/synthetic_review_queue.csv`); ✅ **done 2026-11-29**: one reviewer confirmed/changed AI-suggested labels (59 real + 16 synthetic; 8 + 1 changed); blind 4-model LLM cross-check; no inter-annotator agreement (stated as a limitation) |
| R5 | "evaluate the accuracy, precision, and recall of your labeler" | Part 2 ¶2 | `evaluation/evaluate.py`, `metrics.py`, `run_member_a_v4.py`, `verify_member_a_metrics.py` | ✅ v4 (final labeler) run by Member B on the 16-scenario synthetic held-out set; Member A's real development-set metrics for v3, v4 and v4 Claude verified (115 checks). Real-set numbers are in-sample |
| R6 | "efficiency and performance… computation and memory… How long… How much memory… How much network communication" | Part 2 ¶2 | `evaluation/benchmark.py`, `benchmark_copy_clusters.py`; cost table in `docs/final_evaluation_summary.md` §8 | 🟡 v4 offline cost measured (model load, per-scenario time, memory, quadratic copy-paste check). **Missing: live network cost for current v4.** The only live run covers 40 rows of older code |
| R7 | "analyze the results, explaining reasonings as to why your code performed as it did and present concrete next steps" | Part 2 ¶2 | `docs/independent_error_analysis.md` (policy / classifier / metadata / fixture errors from v4 traces), `evaluation/diagnose_member_a_v4_stage2.py` | ✅ |
| R8 | "select an evaluation method that makes sense given your application" | Part 2 ¶3 | Scenario-level primary metric, with the reasoning written down (`docs/data_schema.md` §1) | ✅ |
| R9 | "detailed instructions on how to run and test your code… runs (without errors)… reproduce your results" | Part 2 ¶4 (bold) | `README_MEMBER_B.md`, `requirements-memberb.txt`, `requirements-member-a-v4.txt`, deterministic seeds, `pytest` suite (73 tests) | ✅ for Member B's results. ⚠ Member A's real-data numbers can't be reproduced until their `fixtures/` ship with the submission |
| R10 | "dataset… in a file named `data.csv`" | Part 1, last ¶ | Root `data.csv` built by `src/prepare_dataset.py` | ✅ |
| R11 | "We do not want you to deal with illegal or severely harmful content" | Part 1 ¶2 | Exclusion rules in `docs/data_collection.md` §6; synthetic abuse kept mild | ✅ |
| R12 | Do not emit labels while testing ("you shouldn't be emitting labels") | Part 0 | Evaluation is offline only; nothing calls the label emitter | ✅ |
| R13 | Two-page PDF: (3) description of your test, (4) results (FP, FN…), (5) analysis/next steps | Deliverables | `docs/report_evaluation_section.md` (≈1-page draft of sections 3–5); full version `docs/final_evaluation_summary.md` | 🟡 drafted; two [TEAM] placeholders (human review, live cost) |
| R14 | Video: "testing approach, running your tests and showing the results", every member speaks | Deliverables | Slide deck with speaker notes (claude.ai artifact; text in `docs/member_b_slides.md`) + demo commands in `README_MEMBER_B.md` | 🟡 slides and script ready; video not recorded |
| R15 | Grading Part 2 (45%): describe collecting/labeling; document test set-up; **argue appropriateness**; empirical acc/P/R; analyze performance; future work | Grading table | All of the above; the "argue appropriateness" point is in `docs/report_evaluation_section.md` §3 | 🟡 everything except human-verified labels and live v4 cost |
| R16 | Discuss ethics; do not label non-notable people in ways that enable doxxing | Part 1 | Pseudonymize IDs in reports; no handles in slides | ✅ |

## 2. Assignment 2 feedback that Member B must fix

| A2 item | Feedback | How the evaluation answers it |
|---|---|---|
| H3 (8/10) | "None gets a clear in-scope or out-of-scope decision, and there's no clear example of what is not harm." | Every scenario carries an explicit `pile_on` = Yes/No/Uncertain **plus a recommended action** (label / review / no label). The guidelines include worked **negative** examples. |
| H3 | "Unclear if the examples are synthetic or real" (−3 rubric line) | A mandatory `source` field (`real` / `synthetic` / `adapted`) is checked by the schema validator. |
| I3 (5/7) | "Precision, recall and false-positive rate have targets, but the targets aren't justified. Only detection is measured; whether the nudges or labels actually reduce harm isn't assessed." | (a) Targets come with a cost-based justification (`evaluation_summary.md` §5). (b) An intervention-usefulness study protocol (`docs/intervention_study.md`) exists but has **not been run**; no harm reduction is claimed. |
| J3 (7/8) | Business effects "stays qualitative, with no plan to measure" | Proxy metrics: false-positive burden on legitimate critics, review-queue load per 1,000 threads (`evaluation_summary.md` §9). |
| I2 (3/4) | "no cost or LLM-throughput estimate" | `benchmark.py` reports per-scenario latency, memory and API calls. v4: offline cost measured; live API cost and Claude token cost **not yet measured** (Claude answers came from a cache). |
| H4 / C1 | ABC thin, AIM missing | Not Member B's job, but the scenario categories map onto ABC (Actor: distinct authors, Behavior: timing/volume, Content: hostility), which gives Member C material to reuse. |

## 3. Acceptance criteria for Member B

- [x] **AC1 Dataset size:** ≥150 underlying post rows **and** ≥40 independent scenarios; both counts reported.
- [x] **AC2 Diversity:** all 10 guideline categories and ≥10 of the 12 stress-test conditions are present (`results/metrics/dataset_stats.json`).
- [x] **AC3 Provenance:** every row has `source`, `collection_method`, `observed_at`; synthetic rows have no real URLs or handles.
- [x] **AC4 Two-level labels:** post-level (`personal_attack`, `directed_at_target`) and scenario-level (`pile_on`, `rationale`, `review_status`).
- [ ] **AC5 Human ground truth:** ≥2 independent annotators per scenario, with agreement (Cohen's κ) and adjudication logged. **Revised: one reviewer only**, so this criterion cannot be fully met; report single-reviewer labels, agreement with the AI draft, and the limitation. *Blocked on teammates. Both review sheets are generated, with no model predictions in them; workflow in `docs/member_a_annotation_review.md`.*
- [x] **AC6 Split:** split by `scenario_id`, seed fixed, ~25–30% held out, no near-duplicate text across splits (checked by test).
- [x] **AC7 Metrics:** accuracy, precision, recall, F1, FPR, FNR, confusion matrix, n, class counts, explicit handling of abstain/missing/uncertain, Wilson 95% CIs.
- [x] **AC8 Baselines:** 3 baselines tuned on dev only, thresholds frozen to JSON before held-out evaluation.
- [x] **AC9 Benchmark:** latency mean/p50/p95, peak memory, API calls; init time separate from inference; environment recorded. v4 offline cost on Apple M5 Pro (MPS) included; live v4 cost still open (§4).
- [x] **AC10 Tests:** `pytest evaluation/` passes; covers schema, missing/malformed rows, duplicates, ordering, grouping, metrics, alignment, split leakage, missing predictions, timing.
- [x] **AC11 Member A integration:** the real v4 `PolicyProposalLabeler` (unmodified) was run on the held-out set through its own replay-fixture format (`evaluation/run_member_a_v4.py`). Member A's `test_policy_labeler.py` gives identical predictions. Result: 0/6 pile-ons, 0/8 false alarms.
- [x] **AC12 Reporting:** `docs/final_evaluation_summary.md`, `docs/report_evaluation_section.md`, slides; verified, reported and future-work items marked separately; v3 results labeled historical.
- [x] **AC13 No fabrication:** no invented real posts, API results, human labels or labeler metrics. Mock results are watermarked `MOCK`.

## 4. Still open (as of 2026-11-28)

| Item | Requirement | Owner | What's needed |
|---|---|---|---|
| ~~Human label review~~ ✅ done | R4, AC5 | Member B | Remaining: send `results/review/real_agreement.md` text to Member A for `ANNOTATION.md` §3 |
| Reproducible real-data results | R9 | Member A | Ship `fixtures/` with the submission; send `predictions.csv` so the 6 missed replies can be confirmed |
| Live network cost of current v4 | R6, I2 | whoever has the labeler's Bluesky login | Live run of v4 on all rows (no paid API needed) |
| Scope decision: are 3–9-account swarms pile-ons? | R7, R15 | team | State the position in the report; it frames the 0/6 held-out result |
| Report placeholders | R13 | Member B, after the items above | Fill the two [TEAM] items in `docs/report_evaluation_section.md` |
| Video | R14 | all | Record; Member B's script is in the slide speaker notes |
| Fresh real held-out set (optional) | R7 next steps | Member B + someone with a Bluesky login | ≥10 conversations collected after 2026-11-27, labeled before v4 runs |

