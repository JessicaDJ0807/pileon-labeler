# Member B: two evaluation slides (for the shared Google Slides deck)

Copy these into the team's deck. All numbers use the **human-reviewed labels** (one reviewer, AI-suggested labels confirmed or changed).
- **Sources:** `results/review/rescored_with_reviewed_labels.json`, `results/member_a_v4/heldout_comparison_reviewed.json`.
- **Tags:** **[verified]** = re-run or recomputed by Member B · **[reported]** = from Member A's results, re-scored with reviewed labels · **[future]** = not done.
- **Don't show real handles or real post text.** The quoted examples below are from our synthetic test set.

---

## Slide 1: Evaluation design and independent stress testing
**Title:** *Precise on what it was tuned on, blind to small swarms*

**Left: two datasets, never pooled**

| | Real development set | Synthetic held-out set |
|---|---|---|
| Data | 24 real conversations (264 posts) | 16 written scenarios, frozen before v4 existed |
| Role | Member A tuned v4 on it | independent test, real labeler run unmodified |
| v4 result | pile-on posts **4/5**, attacking replies **9–10/17**, 0–1 false positives [reported] | pile-ons **0/6**, false alarms **0/9** [verified] |

- **Visual:** `results/figures/member_a_label_performance_reviewed.png` (v3 vs v4 vs Claude on the real set).
- **v3 → v4 on the real set:** reply recall 3–4/17 → 9–10/17 (Claude option: 13–14/17). **These are in-sample numbers:** several new rules match the exact wording of v3's misses.
- **Ranges** (e.g. 9–10/17): one row's prediction can't be deduced without Member A's per-row predictions.

**Right: same 15 held-out scenarios, every system**
- **Visual:** `results/figures/heldout_v4_vs_baselines_reviewed.png`.

| System | Pile-ons caught | False alarms |
|---|---|---|
| v4 labeler (final) | 0 of 6 | 0 of 9 |
| One hostile word | 6 of 6 | 4 of 9 |
| Reply volume | 5 of 6 | 9 of 9 |
| A2 prototype | 1 of 6 | 0 of 9 |

- **Why 0/6:** v4 skips any thread with fewer than 10 replies or about 10 attackers, and every pile-on we wrote involves 3–10 accounts. It's a design choice, not a model bug.

*Speaker note:* "Does v4 generalize? To small swarms, no, by design. To large swarms it hasn't seen, we don't know yet. That needs a fresh real test set."

---

## Slide 2: Error analysis and limitations
**Title:** *What still fails, and what we can't claim*

**Remaining errors**
- **Scope [verified]:**
  - 5 held-out pile-ons had under 10 replies;
  - one public-figure swarm was 60% abusive but had about 6 attackers, so it went to review;
  - a pure "lol / 🤡" swarm scores 0% abuse;
  - on the real set, the human review added one small heated thread as a pile-on, and every version misses it.
- **Classifier [verified]:** run on every held-out reply, it finds 20 of 43 attacks. It misses third-person mockery (*"this man is a walking joke"*), bare insults (*"moron"*) and dismissals (*"nobody cares, attention seeker"*).
- **Real data [reported]:** v4 misses 7–8 of 17 attacking replies, likely name or handle jokes and quote-dunks without insult words. It has 0–1 false positives.

**Caveats (say them out loud)**
- **One human reviewer**, confirming AI-suggested labels: no inter-annotator agreement.
  - A blind four-model LLM cross-check found agreement high on conversations and scenarios (κ 0.64 / 0.81) but low on replies (κ 0.39).
- **Thresholds and rules were tuned on the same 24 conversations we report:** a best case.
- **Cost [verified]:**
  - ~0.3 s and ~0.8 GB per conversation offline;
  - the copy-paste check is quadratic (about 3 s for a 250-reply thread, 76 s at 1,000);
  - the only live-API run is 40 rows of **older code**;
  - Claude's cost is unmeasured (its answers came from a cache).

**Next [future]**
1. A second human reviewer, to report real agreement.
2. A fresh real held-out set, labeled before v4 runs.
3. Team decision: count 3–9-account swarms as pile-ons, and send them to human review rather than auto-labeling.
4. A live cost run of current v4.

*Speaker note:* "No harm-reduction claim. That needs the user study in our protocol."
