# Evaluation slides: Member B section (≈3 slides, ~3 minutes)

> **Superseded for presentation by `docs/member_b_slides.md` (v4, 2026-11-28).** Kept as the baseline-only outline; the Member A row below is now filled from the v4 held-out run.

Figures are in `results/figures/`. Every number comes from `results/metrics/summary.md` or `results/member_a_v4/heldout_comparison.json`. Items marked ⏳ are placeholders. Do not present them as results.

---

## Slide 1: How we built a test set that can't be gamed by volume
**Title:** *Testing pile-ons, not toxicity*

- **Unit = scenario**, not post: a target + every reply/quote/@mention in the window. A lone "lol" is fine; ten strangers posting "lol/🤡/ratio" at someone's first conference talk is not.
- **54 scenarios / 508 posts** across 10 policy categories, with every scenario given an explicit decision: *label* / *review* / *no label* (fixes the A2 "no clear in/out-of-scope" feedback).
- **Hard negatives on purpose:** harsh-but-legitimate criticism ("this argument is stupid"), viral disagreement, birthday floods, friends' banter, insults aimed at a politician in a screenshot.
- **Honest provenance:** synthetic, labelled `synthetic` on every row; real collection pipeline built and smoke-tested (4 live threads in the annotation queue); 2-annotator rubric + Cohen's κ + adjudication (⏳ annotation in progress).
- **No leakage:** split by scenario, 30% held out and frozen; Member A only sees dev labels; every held-out run is logged.

*Visual:* a 2×2 of example cards (pile-on ✔ label · criticism ✘ no label · single harasser ✘ · sarcasm → review) built from synthetic scenarios S001, S019, S036 and S044.
*Speaker note:* "We decided what counts as a pile-on *before* we saw any model output."

---

## Slide 2: Results: does the labeler beat the shortcuts?
**Title:** *Volume is not harassment, and now we can show it*

*Visual:* `results/figures/comparison_heldout.png` (bars: precision / recall / F1 / FPR).

| Held-out (n = 14 decided scenarios) | Precision | Recall | F1 | FPR |
|---|---|---|---|---|
| Volume ≥ 5 | 0.38 | 0.83 | 0.53 | **1.00** |
| Volume + distinct authors | 0.38 | 0.83 | 0.53 | **1.00** |
| One hostile word | 0.67 | 1.00 | 0.80 | 0.38 |
| A2 prototype (offline) | 1.00 | **0.20** | 0.33 | 0.00 |
| **Our labeler (Member A v4, local NLI)** | — (no labels) | **0.00** (0/6; S008 to review) | — | **0.00** (0/8) |

- The volume rules flag **every** busy thread. The A2 prototype is too cautious: it skips swarms smaller than ~10 accounts.
- The bar to beat is the keyword rule's **false positives** on criticism, satire and single harassers.
- Small n means wide intervals (e.g. recall 95% CI 0.61–1.0). Say this out loud.

*Speaker note:* "Precision is our priority: a wrong label brands legitimate critics as harassers."

---

## Slide 3: Where it breaks, what it costs, what's next
**Title:** *Failure modes & feasibility*

- **Failure modes (error analysis):** abuse aimed at someone else · one harasser mistaken for a crowd · sarcasm and friends' banter · obfuscated or emoji-only abuse · "this guy is a loser" (third-person) · quote-post swarms.
  *Visual:* `results/figures/errors_by_category_heldout.png`
- **Cost:** baselines ≈0.03 ms per thread; the A2 prototype ≈6 ms per thread, but **5 s for a 1,000-reply thread** (quadratic copy-paste matching), *before* the NLI model (≤240 model passes per thread). Our labeler (v4, replay, M5 Pro MPS): ~0.3 s per held-out scenario, ~0.8 GB with the NLI model loaded (`docs/final_evaluation_summary.md` §8).
- **Limits:** synthetic data flatters keyword methods; labels not yet human-verified; 54 scenarios.
- **Next:** 2-annotator labels + κ → real candidate + control threads → one frozen held-out run → a vignette study testing whether the *label* helps people tell pile-ons from criticism (`docs/intervention_study.md`). Detection accuracy alone does not show reduced harm.

*Live demo command (video):*
```bash
python -m pytest evaluation/ -q && python evaluation/evaluate.py --suite --no-mock
```
