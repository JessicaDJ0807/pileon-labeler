# Group 11: Member B (data collection, testing & evaluation)

CS 5342 Fall 2026, Assignment 3. Harm: **pile-on harassment** on Bluesky.
Member A owns `policy_proposal_labeler.py`. This folder evaluates it and does not implement it.

## Setup (Python 3.12, from the project root)
```bash
python -m venv .venv && source .venv/bin/activate      # or: uv venv .venv
pip install -r requirements-memberb.txt                # atproto only needed for discovery.py / reference
```
No credentials are needed for anything except search-based candidate collection
(`export BSKY_HANDLE=… BSKY_APP_PASSWORD=…`; never commit them).

## Reproduce every result (≈1 minute, offline)
```bash
python src/prepare_dataset.py              # rebuild data.csv, scenario_labels.csv, splits (respects the freeze)
python -m pytest evaluation/ -q            # 78 tests (54 framework + 12 Member A audit + 7 v4 adapter)
python evaluation/evaluate.py --suite      # all systems × dev/held-out -> results/metrics/summary.md
python evaluation/error_analysis.py        # FP/FN reports -> results/error_analysis/
python evaluation/benchmark.py --all       # latency/memory/network -> results/benchmarks/summary.md
```
The split (`datasets/held_out/FROZEN.json`) and baseline thresholds (`results/metrics/frozen_thresholds.json`) are frozen. Do not rerun `--freeze` or `baselines.py --tune` (it refuses without `--retune`).

## Evaluate Member A's labeler
**Done for v4:** Member A's actual interface is `moderate_post(url)` over replay fixtures, so v4 is run through
`evaluation/run_member_a_v4.py` (see the section below), not the generic adapter. The generic route below remains for
any labeler that takes post dicts: put `policy_proposal_labeler.py` in the project root exposing `predict_scenario(posts)`, a class with
`.predict_scenario`, or `moderate_post(post) -> list[str]` (see `docs/integration_contract.md`), then:
```bash
python evaluation/evaluate.py --predictor member_a --split dev       # tuning: dev only
python evaluation/evaluate.py --predictor member_a --split heldout   # once, when frozen
python evaluation/benchmark.py --predictor member_a
```

## Files
| Path | Purpose |
|---|---|
| `data.csv` | **Required by spec.** 508 post rows / 54 scenarios; first 8 columns = assumed assignment schema |
| `scenario_labels.csv` | Scenario-level ground truth: `pile_on`, action, rationale, review status |
| `discovery.py` | Teammate's A2 discovery script, **unmodified** |
| `src/discovery_patched.py` | Copy with 2 bug fixes (diff: `docs/discovery_patch.diff`) |
| `src/synthetic_scenarios.py` | Hand-written synthetic scenarios + designer-intended labels |
| `src/schema.py` | Field definitions + validators shared by all scripts |
| `src/prepare_dataset.py` | Builds dataset, group-stratified frozen split, Member-A-safe files, stats |
| `src/collect_data.py` | Read-only Bluesky collector (candidate / control-feed / control-author / manual URL) |
| `src/annotation.py` | Blind annotation queues, Cohen's κ, adjudication |
| `evaluation/metrics.py` | Metrics with explicit uncertain / abstain / missing handling, Wilson CIs, κ |
| `evaluation/labeler_adapter.py` | Integration contract implementation; strips labels before prediction |
| `evaluation/evaluate.py` | Evaluation CLI and `--suite` |
| `evaluation/baselines.py` | B1 volume, B2 hostile lexicon, B3 volume+authors; dev-only tuning |
| `evaluation/discovery_reference.py` | A2 prototype run offline as a reference predictor |
| `evaluation/mock_predictor.py` | Signal-free MOCK predictor for pipeline checks only |
| `evaluation/benchmark.py` | Latency, memory, network-call and scaling benchmark |
| `evaluation/error_analysis.py` | FP/FN reports with suggested causes, category breakdown |
| `evaluation/test_evaluation.py` | pytest suite |
| `datasets/development/`, `datasets/held_out/` | Split files; `FROZEN.json` manifest |
| `datasets/for_member_a/` | Dev with labels + held-out **without** labels |
| `datasets/annotations/` | Annotator queues + scenario cards (contain real text: not for publication) |
| `datasets/raw/` | Live collection runs + API cache (git-ignored) |
| `results/` | metrics JSON/CSV, figures, error analysis, benchmarks |
| `docs/` | requirements checklist, discovery review, schema, annotation guidelines, collection, integration contract, evaluation summary, slides outline, intervention-study protocol |

## Status
Done: dataset (synthetic), schema, rubric, collector (live-tested), annotation tooling, evaluation, baselines, reference, benchmark, error analysis, tests, docs.
Waiting on: **two human annotators** for both review sheets; Member A's real-data `fixtures/` + `predictions.csv` (to reproduce their development-set numbers); a live cost run of current v4; a teammate with Bluesky credentials for candidate collection.

## Member A's labeler: audit (v3, v4) and independent held-out run (updated 2026-11-28)
Member A's files (`member A/` = v3 hand-off; `pileon-labeler/` = v4 repository) are read-only and are never modified. Tests hash every one of them before and after.
```bash
python evaluation/audit_member_a_data.py         # data.csv structure, consistency, flags, 90-row review queue
python evaluation/verify_member_a_metrics.py     # v3 / v4 NLI / v4 Claude / live run: 115 arithmetic checks + figures
python evaluation/make_synthetic_review_queue.py # blind 2-reviewer sheet for our scenarios (held-out first)
python evaluation/make_reviewer_sheets.py       # blind sheets per reviewer -> results/review/ (real ones are PRIVATE)
python evaluation/merge_reviews.py merge|finalize ...   # agreement, kappa, adjudication, corrected labels (docs/reviewer_instructions.md)

# run the REAL v4 labeler on our scenarios (needs the arm64 venv with torch; see requirements-member-a-v4.txt)
.venv-a/bin/python evaluation/run_member_a_v4.py --split heldout     # independent test (logged); also --split dev
.venv-a/bin/python evaluation/diagnose_member_a_v4_stage2.py --split heldout   # classifier-only diagnostic
.venv-a/bin/python evaluation/compare_heldout_systems.py             # v4 vs baselines, same 14 scenarios
.venv-a/bin/python evaluation/benchmark_copy_clusters.py             # copy-paste check scaling (slow: ~30 min)
python -m pytest evaluation/ -q                                      # 78 tests
```
| File | Purpose |
|---|---|
| `docs/final_evaluation_summary.md` | **Report-ready** testing & evaluation section (v4) |
| `docs/member_b_slides.md` | Two evaluation slides |
| `docs/independent_error_analysis.md` | v4 errors: held-out traces (policy / classifier / metadata / fixture) + real dev set |
| `docs/evaluation_comparison.md` | Real dev set vs synthetic held-out; v4 vs baselines; scope decision |
| `docs/member_a_evaluation_audit.md` | Audit: §0 = v4, §1–6 = v3 (historical) |
| `docs/member_a_annotation_review.md` | Two-reviewer workflow for both review sheets |
| `docs/member_a_error_analysis.md` | v3 history only (superseded) |
| `results/member_a_v4/` | v4 held-out/dev summaries, per-post traces, fixtures, Member-A-format CSVs, comparisons, benchmark |
| `results/member_a_annotation_review_queue.csv`, `results/synthetic_review_queue.csv` | Review templates (reviewer columns intentionally blank; no model predictions) |
| `results/figures/member_a_*.png`, `heldout_v4_vs_baselines.png`, `member_a_v4_copy_cluster_scaling.png` | Figures |
