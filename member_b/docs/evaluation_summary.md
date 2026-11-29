# Evaluation summary: pile-on harassment labeler (Group 11, Member B)

> **Read this first: status legend**
> ✅ **Completed and measured**: dataset, annotation tooling, evaluation/benchmark harness, 3 baselines, A2-prototype reference.
> **Update 2026-11-28:** Member A's v4 labeler (`pileon-labeler/`) has now been run on the held-out split (row below, §7). The current cross-dataset summary is `docs/final_evaluation_summary.md`.
> ⏳ **Pending, not measured**: human (2-annotator) verification of labels; real-data scenarios in the scored set; intervention study.
> All current ground truth is **designer-intended labels on synthetic scenarios** (not yet human-verified). Treat every number below as a *preliminary test of the test set and baselines*, not as labeler performance.
> Regenerate everything with `python evaluation/evaluate.py --suite && python evaluation/benchmark.py --all && python evaluation/error_analysis.py`.

## 1. Dataset construction and provenance ✅
- **508 post rows** in `data.csv` (452 interactions: 414 replies, 24 quotes, 14 mentions; 55 root posts; 1 context post), grouped into **54 independent scenarios** (53 split groups: two "crew" scenarios share accounts and stay together).
- **All 54 scored scenarios are synthetic**, hand-written to cover the 10 guideline categories and 28 stress-test tags (emoji-only dunks, copy-paste, obfuscation, Spanish, third-party targets, quoted private user, deleted root, missing timestamps/authors, slow burn, truncation …). Abuse is deliberately mild.
- **4 real public threads (72 posts)** were collected by the live collector as a smoke test (control strategy, no auth). They sit in the annotation queue and are **not scored** until two humans label them.
- Planning targets vs. actual (scenarios): clear pile-on 33% (target 30%) · legit criticism 19% (20%) · high-volume benign 13% (15%) · single-account 7% (10%) · mixed/ambiguous 28% (25%).
- Labels: **21 Yes / 26 No / 7 Uncertain**. Every scenario has an explicit decision **and** action (`label` / `review` / `no_label`), which answers the A2 H3 feedback.

## 2. Unit of analysis ✅
**Scenario** (target + interactions in a window) is primary, because a pile-on is collective: a lone "lol" is harmless, while ten unconnected "lol/🤡/ratio" replies to a personal milestone are not. Post-level labels (`personal_attack`, `directed_at_target`) are secondary diagnostics. Member A's per-post labels, if any, are aggregated to scenarios by a documented rule (`docs/integration_contract.md`).

## 3. Annotation methodology ✅ rubric / ⏳ human labels
Rubric: `docs/annotation_guidelines.md`. Three cumulative conditions (identifiable target; >1 abusive account; cumulative intimidation judged holistically) plus explicit anti-shortcuts: no fixed counts, volume ≠ harm, account age ≠ malice, unknown relationship ≠ stranger, and no coordination claims without evidence.
Process: ≥2 independent annotators on blind, per-annotator-shuffled queues (labels, categories and predictions hidden) → Cohen's κ (3-class and binary) → third-person adjudication; **no consensus ⇒ `Uncertain`** (100% consensus not required). Human labels override designer labels and any disagreement is reported. *Queue generated (58 scenarios, 104 required post-level labels); annotation not yet done.*

## 4. Dataset statistics ✅
| | Dev | Held-out | Total |
|---|---|---|---|
| Scenarios | 38 | 16 | 54 |
| Yes / No / Uncertain | 15 / 18 / 5 | 6 / 8 / 2 | 21 / 26 / 7 |
| Interactions per scenario (min / median / max) | | | 4 / 7 / 20 |
Post-level designer labels on interactions: personal attack Yes 153 / No 265 / Uncertain 34. Full stats: `results/metrics/dataset_stats.json`.

## 5. Evaluation setup, and why it is appropriate ✅
- **Split by scenario group**, stratified by (bucket, label), seed 5342, 30% held out, frozen (`datasets/held_out/FROZEN.json`). Tests check that no scenario or group straddles splits and that no near-duplicate text crosses them. Member A gets dev with labels and held-out **without** labels.
- **Metrics:** accuracy, precision, recall, F1, FPR, FNR and the confusion matrix, with explicit denominators and **Wilson 95% CIs** (important at n≈14).
- **Uncertain ground truth** is excluded from binary metrics, and the system's behaviour on those cases is reported separately (ideal: `review`). **Abstentions (`review`)** are excluded, with coverage reported, and also shown counted as positive and as negative. **Missing predictions** (crash/None) count as **errors**, never as free negatives.
- **Why this design fits the harm:** it is scenario-level (the harm is collective). Its negatives are deliberately hard (harsh-but-legitimate criticism, viral disagreement, banter, third-party abuse), so a system cannot score well by detecting volume or toxicity alone, which are exactly the shortcuts A2 rejected. Precision is emphasized because a false "pile-on" label on a thread of legitimate critics implicitly brands the critics as harassers.
- **Proposed targets (justified, answering A2 I3):** precision ≥ 0.80 on `label` decisions (a false label publicly stigmatizes critics and erodes subscriber trust); recall ≥ 0.60 (misses fall back to existing user tools such as block, hide reply and reply controls, so a miss costs less than a false accusation); `review` ≤ 20% of decided scenarios (human-review capacity).

## 6. Baseline comparison ✅ (thresholds tuned on dev only, frozen before held-out)
| System | Split | n | TP | FP | TN | FN | Prec | Rec | F1 | FPR |
|---|---|---|---|---|---|---|---|---|---|---|
| B1 volume (≥5 interactions) | dev | 33 | 15 | 15 | 3 | 0 | 0.50 | 1.00 | 0.67 | 0.83 |
| B2 hostile lexicon (≥1 hit) | dev | 33 | 14 | 7 | 11 | 1 | 0.67 | 0.93 | 0.78 | 0.39 |
| B3 volume ≥5 & authors ≥5 | dev | 33 | 15 | 14 | 4 | 0 | 0.52 | 1.00 | 0.68 | 0.78 |
| A2 discovery.py (reference) | dev | 32 | 0 | 0 | 18 | 14 | — | 0.00 | — | 0.00 |
| B1 volume | **held-out** | 14 | 5 | 8 | 0 | 1 | 0.38 | 0.83 | 0.53 | 1.00 |
| B2 hostile lexicon | **held-out** | 14 | 6 | 3 | 5 | 0 | 0.67 [0.35–0.88] | 1.00 [0.61–1.0] | 0.80 | 0.38 |
| B3 volume & authors | **held-out** | 14 | 5 | 8 | 0 | 1 | 0.38 | 0.83 | 0.53 | 1.00 |
| A2 discovery.py (reference) | **held-out** | 13 | 1 | 0 | 8 | 4 | 1.00 [0.21–1.0] | 0.20 [0.04–0.62] | 0.33 | 0.00 |
| **Member A v4 (local NLI, real labeler)** | **held-out** | 13 | 0 | 0 | 8 | 5 | — | 0.00 [0.00–0.43] | — | 0.00 [0.00–0.32] |

(Held-out n = 16 scenarios minus 2 Uncertain; the reference abstained on 1 (S001) and v4 routed 1 to review (S008). Per-scenario grid: `results/figures/heldout_v4_vs_baselines.png`. Figure: `results/figures/comparison_heldout.png`.)

**What this shows so far.** (1) **Volume is useless as a detector:** volume baselines flag every busy thread (held-out FPR 1.00), confirming the A2 claim that "volume alone is insufficient". (2) **Distinct-author counts add nothing** over raw volume here (B3 ≈ B1). (3) **A one-word hostile lexicon is a strong baseline on this synthetic set** (F1 0.80 held-out). That is partly a dataset artifact (§10), and the bar Member A's labeler must clearly beat, especially on its false positives: harsh-but-legitimate criticism (S020), single-account harassment (S037), satire among friends (S043). (4) **The A2 prototype, offline, almost never fires** (dev recall 0.00, held-out 0.20). Its stage-1 gate needs ≥3 behaviour points (e.g. ≥10 strangers, or a burst ≥8) before checking directedness, so small swarms of 4–8 accounts, the majority of our positives, are skipped ("stage 2 skipped: weak behavior signal"). Caveat: offline it lacks the spike/sockpuppet/hidden-reply signals and the NLI model (keyword fallback), so this is a lower bound.

## 7. Precision / recall / accuracy / F1 of Member A's labeler ✅ (v4, held-out, run once)
- **What was run:** Member A's v4 `PolicyProposalLabeler` (`pileon-labeler/`, commit 2519c39, local NLI, default thresholds, unmodified). Member B's scenarios were converted to v4's replay fixtures (`evaluation/run_member_a_v4.py`).
- **Result:** 0 of 5 decided pile-ons labeled, 0 of 8 non-pile-ons labeled, and S008 routed to review (excluded from this row, per the abstention policy). Counted as "no label", that is 0/6 recall and 0/8 FPR (`results/member_a_v4/heldout_comparison.json`).
- **Why:** every miss is v4's scope rule: fewer than 10 replies+quotes, or fewer than ~10 attackers. Details: `docs/independent_error_analysis.md`.
- **Development set:** v4's own numbers on Member A's real data are in-sample (`docs/final_evaluation_summary.md`).

## 8. False-positive / false-negative analysis ✅ for baselines & reference
Per-run reports in `results/error_analysis/*.md` (cause suggestions are rule-based and must be confirmed manually).
- **Volume baselines, FPs:** every high-volume benign thread (birthday, cat photo, help request), all legitimate-criticism threads, and third-party abuse → *overreliance on volume*.
- **Lexicon baseline, FPs (10 across dev + held-out, manually checked):** harsh words aimed at ideas (S020 "this argument is stupid"); single-actor harassment (S036, S037, S038); banter and satire among friends (S043, S049); insults aimed at a third party, a politician in a screenshot (S045) or repliers fighting each other (S054) → *misclassification of hostility; failure to identify the target; no distinct-actor reasoning*. Two FPs are pure lexical misfires that the rule-based tagger wrongly attributed to "volume": S030 (cat photo, "🤡 cucumber strikes again") and S034 (cleanup Q&A, "will there be **trash** bags?"). This shows why suggested causes must be confirmed by hand. **FN (dev):** S010, obfuscated insults ("ur s0 p@thetic", "id10t") → *lexical coverage*.
- **A2 reference, FNs (held-out):** quote-post swarm on a reporter (S003, *cross-channel under-weighted*); 3-account severe cluster on a nurse (S006, *threshold sensitivity*); third-person mockery "this guy is a loser" (S011, *target identification*: the keyword fallback needs "you"); a multi-account swarm with copy-paste text (S052).
- **On Uncertain gold:** the lexicon baseline commits to Yes/No on all 7 (never `review`); the A2 reference says `not_pile_on` on all 7. Neither routes ambiguity to humans.
- **Dev → held-out gap:** B2 F1 0.78 → 0.80, B1 0.67 → 0.53, reference 0.00 → 0.33. With n≈14, these moves are within the CIs; do not read them as generalization evidence.

## 9. Runtime and memory ✅ (Member A v4: see `docs/final_evaluation_summary.md` §8)
Environment: Apple M5 Pro (18 cores, 48 GB). **Python 3.12 x86_64 running under Rosetta 2** (pessimistic absolute times); CPU only; torch not installed; batch = 1 scenario; 5 repeats; offline, no network responses (0 network calls measured during inference for all systems).

| System | init (s) | ms/scenario mean / p50 / p95 | ms/post | max RSS (MB) |
|---|---|---|---|---|
| Baselines (each) | ~0.04 | 0.03 / 0.03 / 0.07 | 0.004 | ~80 |
| A2 discovery.py reference (keyword mode) | 0.39 | 5.8 / 3.6 / 18.4 | 0.54 | 104 |

**Scaling (one thread with N interactions):** baselines are linear (2.7 ms at N=1000). **The A2 prototype is super-linear: 0.15 s at N=100, 0.91 s at N=300, 5.2 s at N=1000**, consistent with pairwise `SequenceMatcher` in `copy_clusters` and the O(n²) window scan. A viral thread could cost seconds before any NLI. **NLI cost (not measured here):** discovery.py sends up to 60 interactions × 4 hypotheses = 240 DeBERTa-base passes per candidate; expect this to dominate. Member A's benchmark must report model-init vs. inference time and CPU vs. GPU/MPS.
**Live data cost (collector):** 13 API calls and 0.35 MB for 4 threads/72 posts (≈3.3 calls per scenario, unauthenticated, uncached first run); reruns are served from cache (0 calls). Candidate discovery adds 24 queries × pages of `searchPosts` plus ~3 calls per candidate thread.
**Proxy business cost (A2 J3):** review-queue load = abstention rate × threads screened; e.g. 10% `review` on 1,000 flagged threads/day = 100 human reviews/day.

## 10. Limitations and future improvements
**Limitations.** (1) Synthetic-only scored set; labels not yet human-verified. (2) **Lexical artifact:** synthetic abuse uses common insult words, which flatters keyword methods. Real pile-ons use coded language, images and quote-dunks without text. (3) Small n (54 scenarios; 14 decided held-out), so CIs are wide. (4) One author wrote both the data and the baselines (lexicon written independently of discovery.py, but by the same person as the data). (5) Depth-1 threads only; no image understanding. (6) The A2 reference is evaluated offline with missing signals. (7) Held-out labels are in the shared repo (honor system, mitigated by the eval log). (8) Detection accuracy ≠ harm reduction (§ intervention study, not run).
**Next steps.** ① Two-annotator labelling + κ; ② collect ≥20 real scenarios (candidate + control) and report candidate-vs-control metrics separately; ③ ~~run Member A's labeler on held-out once~~ done 2026-11-28 (v4: 0/6, 0 FP); ④ add adversarial real-style cases with no insult words (quote-dunks, screenshots, coded terms); ⑤ benchmark with the NLI model on CPU and MPS; ⑥ replace pairwise copy-cluster matching (MinHash/shingling) to remove the O(n²) blow-up; ⑦ run the vignette study (`docs/intervention_study.md`).
