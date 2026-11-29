# Member B: two evaluation slides (complement Member A's technical slides)

Numbers come from `results/member_a_metrics_verification.json` (development set) and `results/member_a_v4/` (independent held-out). **Do not show real handles or real post text.** The quoted examples below are synthetic or paraphrased.
Tags: **[verified]** = re-run or recomputed by Member B · **[reported]** = Member A's number, arithmetic checked · **[future]** = not done.

---

## Slide 1: Evaluation design and independent stress testing
**Title:** *Precise on the swarms it was tuned on; blind to small ones*

**Left: two datasets, never pooled** (visual: `results/figures/member_a_label_performance.png`)

| | Real development set | Synthetic held-out |
|---|---|---|
| Data | 24 real conversations (264 posts) | 16 written scenarios, frozen before v4 existed |
| Role | Member A tuned v4 on it | independent test |
| v4 result | posts **4/4**, replies **10/16**, 0 false positives [reported] | pile-ons **0/6**, false alarms **0/8** [verified] |

- v3 → v4 on the development set: reply recall 4/16 → 10/16 (Claude option: 14/16). **These are in-sample numbers:** several new rules match the exact wording of v3's misses.

**Right: same 14 held-out scenarios, every system** (visual: `results/figures/heldout_v4_vs_baselines.png`)
- v4: catches 0/6 and fires on 0/8. Hostile-word baseline: catches 6/6, false alarms on 3/8. Volume baselines: false alarms on 8/8.
- **Why v4 catches none:** every pile-on we wrote has under 10 replies or under ~10 attackers, and v4 deliberately skips those threads.

*Speaker note:* "Does v4 generalize? To small swarms, no, by design. To large unseen swarms we don't know yet. That needs a fresh real held-out set."

---

## Slide 2: Error analysis and limitations
**Title:** *What's left to fix, and what we can't claim yet*

**Remaining errors**
- **Scope (held-out) [verified]:** 5 pile-ons fall below the ≥10-reply check. One public-figure swarm is 60% abusive but has only ~6 attackers, so it goes to review. A pure "lol / 🤡" swarm scores 0% abuse.
- **Classifier [verified]:** run on every held-out reply, it finds 20 of 43 attacks. It misses third-person mockery (*"this man is a walking joke"*), bare insults (*"moron"*) and dismissals (*"nobody cares, attention seeker"*).
- **Real data [reported]:** 6 missed replies (3 attacks, 3 mocking "dunks"). They are likely handle or name jokes and quote-dunks without insult words. 0 false positives, but 12 snarky critiques match the insult rules and are saved only by the thread gate.

**Caveats (say them out loud)**
- **Labels:** real labels were drafted with AI help, synthetic scenarios and labels were also drafted with AI assistance. **No human review yet.** Two blind review sheets are ready.
- **Thresholds and rules were tuned on the same 24 conversations we report:** a best case.
- **Cost [verified]:** v4 NLI on an M5 Pro takes ~4 s to load the model, 0.3 s per scenario and ~0.8 GB of memory. The copy-paste check alone takes ~3 s on a real 250-reply thread and grows quadratically (76 s at 1,000; ~20 min at 4,000). The only live-API run is 40 rows of **older code**; Claude's cost is unmeasured because its answers came from a cache.

**Next [future]**
1. Two-reviewer check of both sheets, then re-score.
2. A fresh real held-out set, labeled before v4 runs.
3. Team decision: is a 3–9-account swarm a pile-on?
4. A live cost run of current v4.

*Speaker note:* "No harm-reduction claim. That needs the user study in our protocol."
