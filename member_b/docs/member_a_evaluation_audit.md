# Audit of Member A's evaluation (Member B, 2026-11-28)

**Inputs audited:**
- **v3 (first hand-off):** `member A/README.md`, `ANNOTATION.md`, `data.csv`, `metrics.json` (unmodified). Covered in §1–§6.
- **v4 (updated hand-off):** Member A's repository `pileon-labeler/`. It contains the source (`policy_proposal_labeler.py`, `pileon/`, `test_policy_labeler.py`), tests, a 19-row synthetic fixture set and `results/` (`metrics.json`, `sweep.csv`, `live_cost/metrics.json`, `llm/metrics_llm.json`, `llm/sweep_llm.csv`). Covered in §0. Nothing under `pileon-labeler/` or `member A/` was modified.

**Still not available:** the real-data `fixtures/` (recorded API responses), `fixtures/llm/` (cached Claude answers), `results/**/predictions.csv` and `review_queue.jsonl`. They are gitignored and "shared within the group separately" (README). **So no real-data number can be reproduced yet.**

**Reproduce this audit:** `python evaluation/audit_member_a_data.py && python evaluation/verify_member_a_metrics.py`

*Real reply text is paraphrased in this public copy; IDs like A-t18-r01 point to rows in the private review sheet.*

Legend: ✅ verified · ⚠ inconsistency / weakness · ❓ cannot be verified without Member A's code or prediction file

---

## 0. Update: Member A's v4 (`pileon-labeler/`, single commit `2519c39`)

### 0.1 What changed and what did not
- ✅ **The ground truth is unchanged.** `pileon-labeler/data.csv` and `ANNOTATION.md` are byte-identical to the `member A/` copies (sha256 recorded in `results/member_a_dataset_audit.json` → `source_copies_identical: true`). All Phase 2 data findings and the 90-row review queue still apply.
- ⚠ **Human review is still undocumented.** The `[team: confirm]` (line 64) and `[team: fill in…]` (line 66) placeholders are still present.
- **The labeler changed (v4).** Per the README and code:
  - a single reply is labeled only on a "confident" attack: an NLI attack score ≥ 0.85, or an insult / person-aimed profanity / dunk regex;
  - hostile text overrides the model's `critique` label;
  - Bluesky-hidden replies that contain an insult count as attacks;
  - a quote-dunk regex was added;
  - an opt-in stage 2 with Claude was added (`--stage2 llm`, `claude-opus-5-5`).

### 0.2 Reported v4 results, scoped to eligible rows (same 264 rows / 24 conversations; in-sample)

| | `potential-pile-on` (24 targets) | `pile-on-reply` (240 replies) | FP |
|---|---|---|---|
| v3 (`member A/metrics.json`) | 3/4 recall, 3/3 precision | 4/16 recall, 4/7 precision | 3 |
| **v4 default, local NLI + rules** (`results/metrics.json`) | **4/4** (Wilson 95% CI 0.51–1.00), 4/4 | **10/16** (0.39–0.82), 10/10 (0.72–1.00) | 0 |
| v4 opt-in Claude (`results/llm/metrics_llm.json`) | 4/4, 4/4 | 14/16 (0.64–0.97), 14/14 | 0 |

- ✅ **Arithmetic is consistent** in all three v4 metrics files: rates match the counts; `any_label` TP equals the per-label sum; per-case-type FP/FN sums match the totals.
- **Accuracy:** 0.977 (v4) vs. 0.924 for labeling nothing.
- **Remaining v4 misses:** 3 `participant_attack` and 3 `participant_dunk` replies. No target is missed, so there is no cascade loss in v4.

### 0.3 Verified from the code ✅
| v3 hypothesis | v4 code |
|---|---|
| Reply labels only under a labeled parent (cascade) | Confirmed: `decide_participant()` returns `[]` unless the parent's category is in `LABELED_CATEGORIES`. Replies by in-network accounts (follow either way) and by the poster are also never labeled. |
| Review routing exists but is unscored | Confirmed: `backlash_review` / `context_limited_review` produce no label and go to `review_queue.jsonl`. The ground truth still has no `review` class, so routing is still unscored. |
| Public-figure 50% rule | Present: `label_share_public = 0.50`, with no `mass_pile_on` shortcut for public figures. It covers verified accounts, 50k+ followers, office-naming bios, and a hand-kept allowlist (`labeler-inputs/pile-on/public-figures.csv`, currently 1 handle: an MP from the test set). It is still untested because the rubric forbids a positive. |
| Copy-paste clustering inherits discovery.py's cost | Yes, in a milder form: `find_copy_clusters` compares each text against each existing cluster with `SequenceMatcher`. That is O(n × clusters), and O(n²) when texts are all distinct. |
| Thresholds | `label_share 0.20` ("picked by sweep: best recall with FPR ≤ 5%"), `min_attackers 10`. In `sweep.csv`, 0.20 and 0.25 tie (recall 0.70, FPR 0), and so do `min_attackers` 10 and 20. |

✅ **Member B re-ran Member A's tests and synthetic set:** `pytest tests/` gives 36 passed, 1 skipped (the `anthropic` package is not installed). Their 19-row synthetic replay set with the keyword fallback (`--no-nli`) scores 19/19. That set is designed by Member A and is not independent.

### 0.4 New weaknesses ⚠
1. **The v4 rules look fitted to the test-set errors. This makes the in-sample problem (§3.8, §6) worse.**
   - New patterns match the exact wording of positives that v3 missed: `dumb ?shit`, `dog ?shit`, `bull ?shit`, `(tweet|post|take) of the day`, `blocked for this` and `shut the fuck up` each match a missed positive (A-t18-r10, A-t17-r08, A-t16-r06, A-t01-r03, A-t17-r02 and others).
   - The README quotes "shut the fuck up" and "dumbshit" as the motivating examples.
   - The Claude prompt says its examples are invented, but it explicitly adds "mocking their name/handle/display name", which was the v3 failure this audit reported.
   - The Claude configuration (post-level rule × reply rule × shares) was chosen from **96 combinations on the same 264 rows** (`results/llm/sweep_llm.csv`).
   - The public-figure allowlist's only handle belongs to a test-set target (one of the MPs' `public_official_backlash` threads), so that thread's handling is also tuned on the test set.
   - **So v4's 0 FP and 10/16 (or 14/16) are fit-to-test numbers, not estimates of performance on new data.**
2. **Five positives match none of the regexes and likely make up most of the 6 misses** ❓: A-t01-r04 (quote-dunk, no insult word), A-t17-r03 (sarcasm), A-t18-r02 (display-name jab), A-t01-r09 ("alt account" jab), A-t18-r01 (handle joke). These are name/handle-dependent jokes and dunks with no insult word. Confirming this needs `predictions.csv`.
3. **The regexes also match 12 negative replies**, for example a reply calling the poster a "loser" for baiting engagement (A-t02-r06), one calling them a "clown" (A-t03-r06) and a rude "shut up" about a food opinion (A-t15-r06) They stay negative only because their threads are not labeled. The 0 FP therefore depends on the thread gate, not on reply-level precision.
4. **The live cost run does not match v4.** `results/live_cost/metrics.json` covers only the first 40 rows: 1 pile-on thread, 4 positive replies. On those rows it reports `pile-on-reply` 0/4 and 1 FP, while the v4 replay reports 0 FP over all 264 rows.
   - The live run therefore came from older code, or from posts that had changed since recording.
   - Its cost figures (below) may not describe v4.
   - Its threshold block matches v4, so the threshold settings cannot tell the two apart.
5. **The Claude run's cost and answers are unverifiable.**
   - `llm_usage` shows 0 requests and 0 tokens, so every answer came from the `fixtures/llm/` cache, which was not shared.
   - Claude's cost per post (tokens, latency, price) has never been measured.
   - It also sends post and reply text to a third-party API. The README discloses this, and it is why the default stays the local model.

### 0.5 Cost: what now exists
| Measurement | Source | Value | Caveat |
|---|---|---|---|
| Replay, v4 NLI | `results/metrics.json` | mean 0.78 s/row, p95 5.4 s, 1,380 NLI items, 569 MB, 0 API calls | Offline; API = 0 by design |
| **Live** | `results/live_cost/metrics.json` | 40 rows: **5.72 API calls/row**, **230 KB/row**, mean 1.83 s, median 0.48 s, p95 19.3 s, 788 MB, 200 NLI items | Only 40 rows (15%); likely pre-v4 code (§0.4.4). The per-row figures average expensive target posts with cheap replies that reuse cached evidence. |
| Claude stage 2 | `results/llm/metrics_llm.json` | 0 requests (fully cached) | **No cost measured** |
| Model initialization vs. inference; CPU vs. MPS | — | not reported | Still missing |

### 0.6 What now needs Member A
- `fixtures/` and `results/predictions.csv` for v4, so Member B can reproduce the numbers and identify the 6 misses.
- `fixtures/llm/` (the Claude answer cache).
- A **live run of the current v4 code on all 264 rows**, or at least a stated code version for `live_cost/`.
- A fresh held-out set annotated **before** the v4 rules are run on it (§6).

### 0.7 Independent held-out result (Member B ran v4; added after §0.1–0.6)
- **What was run:** the unmodified v4 labeler (local NLI, default thresholds) on Member B's 16 frozen synthetic held-out scenarios, through v4's own replay-fixture format.
- **Result:** **0/6 pile-ons labeled, 0/8 false alarms**, 1 sent to review (S008).
- **Why:** every miss is v4's scope rule (fewer than 10 replies+quotes, or fewer than ~10 attackers).
- **Classifier alone (component diagnostic):** stage 2 finds 20 of 43 directed attacks.
- **Cross-check:** Member A's own `test_policy_labeler.py` gives identical predictions on the same fixtures.
- Details: `docs/independent_error_analysis.md`, `docs/evaluation_comparison.md` §1, `results/member_a_v4/`.

> §1–§6 below audit **v3** (the first hand-off). Their data findings remain valid. Where v4 resolves a point, §0 says so.

---

## 1. What Member A built (as described in the README)

Two labels:

| Label | Applied to | Meaning |
|---|---|---|
| `potential-pile-on` | the swarmed post | a wave of out-of-network replies/quotes, a meaningful share personally attacking or mocking the author |
| `pile-on-reply` | a reply/quote | personally attacks or mocks the author **of a labeled pile-on** (so it depends on the thread decision) |

Plus a non-public **review queue** for mixed backlash and image-only posts.

Pipeline: precheck (≥10 replies+quotes) → stage 1 behaviour score (gate 3) → stage 2 zero-shot NLI directedness on ≤60 sampled strangers → stage 3 repeat check → `policy.decide()`.
Label rule: abuse share ≥20% (≥50% for public figures) **and** ~10+ attackers; `mass_pile_on` at ~30+ attackers; review band 15% up to the label threshold.
This is a direct descendant of `discovery.py` (same stage design, same NLI model, same 60-item sample cap).

## 2. Verified facts ✅

| Claim | Evidence |
|---|---|
| 264 rows = 24 target posts + 240 replies/quotes (126 replies, 114 quotes, 0 mentions) | `results/member_a_dataset_audit.json` |
| 4 `potential-pile-on`, 16 `pile-on-reply`, 244 `[]`; no malformed label strings | same |
| 0 duplicate URLs, 0 duplicate rows; all URLs well formed | same |
| 24 conversations, **exactly 10** sampled replies each; every reply's `parent_text` matches its target (0 mismatches) | same |
| Labels are internally consistent with `case_type`: 0 violations of 9 rules (e.g. `participant_attack`/`dunk` ⇔ `pile-on-reply`; reply positives only under labeled targets) | same |
| 7 `BORDERLINE` rows and 8 no-text rows, as ANNOTATION.md states | same |
| Every metric in `metrics.json` follows arithmetically from its TP/FP/FN/TN; per-case-type counts match `data.csv`; FP/FN sums match the totals (**33/33 checks pass**) | `results/member_a_metrics_verification.json` |

**Scope of "verified":** this is arithmetic and internal consistency. **No prediction was reproduced.** Doing that needs `predictions.csv` or the labeler plus its fixtures.

## 3. Inconsistencies and weaknesses ⚠

1. **Denominators inflate per-label accuracy.** `per_label` TN counts every row, including rows that can never carry the label:
   - `potential-pile-on` reports TN = 260, which includes 240 replies. Scoped to the 24 targets, TN = 20 and accuracy is 0.958 (not 0.996).
   - `pile-on-reply` reports TN = 245, which includes 24 targets. Scoped to the 240 replies, TN = 221, accuracy 0.938 and FPR 0.0134 (not 0.0121).
2. **The "1.2% false-positive rate" hides where false positives can occur.** 200 of 240 replies sit in non-pile-on threads and are negative *by design*. Assuming the labeler only emits `pile-on-reply` under a post it labels (as the README describes), its 3 reply FPs must come from the ~17–19 negative replies in the 3 detected threads. There, the reply FPR is roughly **16–18%**. (`cascade_analysis` in the verification JSON lists all four possibilities.)
3. **Overall accuracy is close to the trivial baseline.** Labeling nothing scores 0.924. The reported 0.939 is only 1.5 points higher, while recall over all positives is 0.35.
4. **The rubric and the policy disagree on public figures.**
   - ANNOTATION.md condition 3 excludes public figures and officials criticised for public conduct from `potential-pile-on`.
   - The README policy labels public figures at a 50% abuse share.
   - So any public-figure label would be scored as a false positive. The 50% rule cannot score a single true positive on this data and is therefore **untested**.
5. **Review routing is never evaluated.** The ground truth has no `review` class. The 4 public figure/official threads and the borderline disagreement threads are encoded `[]`. If the labeler routed them to review it scores TN, and so it would if it ignored them. Whether review routing works is unknown.
6. **The ground truth is not independent of the labeler's signals.** Target notes justify labels with follower counts, "~235 strangers", Bluesky-hidden status and "old script missed it". Those are stage-1 features. The two `heated_disagreement` negatives hinge on stranger counts ("only ~12 strangers", "only ~29 strangers"). ANNOTATION.md §3.4 says annotation used only post texts.
7. **Candidate selection is circular.** The positives were found by `find_coordinated_harassment.py` (our `discovery.py`), which uses the same signals as the labeler. ANNOTATION.md acknowledges this.
8. **Same data for tuning and testing.** Thresholds v2/v3 were chosen on this set (ANNOTATION.md §4), so the reported numbers are in-sample upper bounds. See §6.
9. **Reply labels are derivative.** Ten clear personal attacks ("loser", "dipshit", "Dummy.", "clown") are `[]` (`participant_attack_no_pileon`) because their thread is not a pile-on. That is coherent with the policy, but it means reply-level "precision/recall" mixes two decisions: the thread decision and the directedness decision.
10. **Sample-size claims don't match the data.** ANNOTATION.md says 10–15 replies per target; every target has exactly 10. Replies are a ~4% sample of threads with ~235–263 strangers, so reply-level conclusions about a thread rest on 10 replies.
11. **File references are inconsistent.** ANNOTATION.md names `tools/find_coordinated_harassment.py`; the README lists it at the root.
12. **Some labels need information the text doesn't contain.** 4 positive replies depend on the poster's handle or name (A-t17-r08, A-t18-r02, A-t18-r01, A-t01-r09): jokes about the poster's first name, display name or handle. A text-only directedness model may not be able to recover the target from these.

## 4. Annotation status (Phase 4) ⚠ human review not documented

ANNOTATION.md §3 still contains the unfinished placeholders:
- line 64: `**[team: confirm]** Team members reviewed every draft label…`
- line 66: `**[team: fill in, e.g. "two reviewers; disagreements discussed until consensus" or "single reviewer"]**`

The labels were **drafted with AI assistance (Claude)**. There is no evidence of human review, of how many reviewers took part, or of an agreement rule. **Status: human verification pending.** Until it is done, the ground truth is AI-drafted labels, and every reported metric measures agreement with those drafts.
The review workflow and template are in `docs/member_a_annotation_review.md` and `results/member_a_annotation_review_queue.csv` (90 rows).

## 5. What cannot be verified without Member A's code / outputs ❓

- Which target was the false negative, and which 3 critique replies were the false positives (needs `predictions.csv`).
- Whether the cascade assumption holds (reply labels only under labeled posts) (needs `pileon/policy.py`).
- Whether the 4 public/official threads went to the review queue (needs `results/review_queue.jsonl`).
- Threshold sensitivity (needs `results/sweep.csv`).
- Live latency, API calls and KB (needs `results/live_cost/`). **No live cost number exists in the files we have.**
- Whether `pileon/signals.py` inherits the O(n²) `copy_clusters` from discovery.py (5.2 s for 1,000 replies in our benchmark).
- Whether the labeler gives the same results from a clean checkout (`--mode replay` needs `fixtures/`).

## 6. Thresholds and cost reporting (Phase 7)

**Do the data support the thresholds?** Only weakly.
- **20% share and ~10 attackers.** With 4 positive and 20 negative targets, any threshold that separates those 24 points gives the same 3/3 precision. The data cannot distinguish 20% from, say, 30%, and the threshold was chosen on the same 24 conversations. Target recall 3/4 has a Wilson 95% CI of **0.30–0.95**; precision 3/3 has **0.44–1.00**.
- **50% for public figures.** Untested: there is no positive public-figure example, and the rubric forbids one (§3.4).
- **Minimum attackers and the ≥10-interaction precheck.** These exclude low-volume clusters (e.g. 3 accounts insulting a nurse, our synthetic S006) **by design**. Member A's data has no such case, so the cost of this choice is unmeasured.
- **15% review band.** Unscored (§3.5).
- **Optimism risk.** Tuning and testing on the same 4 positives means the reported 1.00 precision and 0.75 recall are best-case. A fresh held-out set that was **not** found with the same discovery signals is the minimum requirement before claiming performance.

**What the cost numbers are.** The `metrics.json` cost block comes from **replay mode** (recorded fixtures):

| Quantity | Value | What it is / isn't |
|---|---|---|
| Inference latency per row | mean 0.758 s, median 0.0 s, p95 5.1 s, max 27.1 s | Offline replay. The median of 0 means most rows exit immediately; cost concentrates on ~24 thread decisions (~8 s each if all time is on targets; derived, not measured) |
| NLI items classified | 1,368 (~57 per target on average; cap 60) | Offline model work |
| Peak memory | 557 MB | Includes the loaded DeBERTa model; model init time is **not separated** |
| API calls / KB | 0 / 0 | **Replay by design. Not a live cost.** |
| Live latency, API calls, KB | — | Referenced (`results/live_cost/`) but **not provided** |
| CPU vs GPU/MPS | — | Not reported |

Do **not** present the replay API counts as live costs. For a live estimate, our collector measured ≈3.3 API calls per thread for root + replies + quotes (unauthenticated, 4 threads). That is a lower bound for Member A's pipeline, which also fetches profiles, relationships, author feeds and hidden replies.
