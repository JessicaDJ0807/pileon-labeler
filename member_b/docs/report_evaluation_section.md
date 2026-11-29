# Report draft: evaluation sections (3)–(5)

*About one page for the two-page PDF. Fill the bracketed [TEAM] items before submitting. Every number traces to `docs/final_evaluation_summary.md` §10.*

---

## 3. How we tested the labeler

**Two test sets, kept separate.**
- **Real development set.** 24 public Bluesky conversations (264 posts: each target post plus a random sample of 10 replies/quotes), collected 26–27 Nov 2026. Candidates came from our discovery script; targets were then picked by hand.
  - 4 conversations are pile-ons. The other 20 are deliberately hard negatives: insults aimed at a third party, backlash against public officials, viral threads, and a brand complaint.
- **Synthetic stress set.** 54 hand-written scenarios (508 posts) covering 10 policy categories and 28 edge conditions: quote-dunks, third-person mockery, single-account harassment, satire among friends, sockpuppets, and harsh but legitimate criticism.
  - 16 scenarios were frozen as a **held-out set before the final labeler existed**, and every run on it is logged.

**Ground truth.**
- *Real set:* labels drafted with AI assistance against a written rubric. A pile-on needs multiple out-of-network accounts personally attacking or mocking one identifiable poster; criticism, support and third-party insults are never positive.
- *Synthetic set:* the designer's intended labels, including an explicit *Uncertain* class.
- [TEAM: replace this sentence once review is done: "Two members independently reviewed all positives, all borderline rows and a sample of negatives (Cohen's κ = __); disagreements were resolved by __."] Until then, the labels are unreviewed.

**Why this evaluation fits a pile-on labeler.**
- A pile-on is a property of a *conversation*: one "lol" is harmless, while ten strangers posting "lol" at a person's milestone are not. So the primary unit is the conversation (the target post's `potential-pile-on` label), and reply-level labels are scored separately.
- Positives are rare (7.6% of real rows): a labeler that labels nothing scores 92% accuracy. We therefore report per-label precision and recall with Wilson 95% intervals rather than accuracy, and count conversations, not posts. The 264 real rows are only 24 independent conversations.

**What we ran.**
- The final labeler (v4, local NLI model, default thresholds), in replay mode with recorded API responses. No labels were emitted.
- On the held-out set, we converted each scenario into the labeler's replay format and ran the unmodified labeler.
- Baselines (volume, distinct authors, hostile keywords) were tuned only on the synthetic development split.

## 4. Results

| | Pile-on posts caught | Attacking replies caught | False positives |
|---|---|---|---|
| Real set, v3 (earlier iteration) | 3/4 | 4/16 | 3 critics flagged |
| **Real set, v4 (final, default)** | **4/4** (95% CI 0.51–1.00) | **10/16** (0.39–0.82) | **0** |
| Real set, v4 with optional Claude classifier¹ | 4/4 | 14/16 | 0 |
| **Synthetic held-out, v4** | **0/6** (0.00–0.39) | 0/36 | **0/8** |
| Synthetic held-out, hostile-keyword baseline | 6/6 | – | 3/8 |
| Synthetic held-out, volume baseline | 5/6 | – | 8/8 |

¹Answers replayed from a saved cache; not tested on held-out data, and cost not measured.

The real-set rows are **in-sample**: v4's thresholds and rules were tuned on these 24 conversations.

**Cost** (Apple M5 Pro, replay):
- loading the NLI model ≈ 4 s;
- ≈ 0.3 s per held-out conversation, and 0.78 s per real post on average (p95 5.4 s);
- ≈ 0.6–0.8 GB peak memory.

The labeler's copy-paste check grows quadratically: about 3 s for a 250-reply thread and 76 s for 1,000 replies. [TEAM: add live-run API calls and KB per post for the current version once measured. The existing live run used older code.]

## 5. Analysis and next steps

**Why it performed this way.**
- **Policy scope, not the model, explains the held-out result.** v4 never labels a thread with fewer than 10 replies+quotes or fewer than about 10 attackers ("five attackers is an argument, not a swarm").
  - Every held-out pile-on we wrote involves 3–10 accounts, so all were skipped. One public-figure swarm was 60% abusive but had only about 6 attackers, so it went to human review.
  - The same rule gives v4 its strength: no false alarms on harsh criticism, single-account harassment, satire, third-party targets or public-official backlash, in either dataset.
- **The reply classifier is the second bottleneck.** Run on every held-out reply, it finds 20 of 43 directed attacks (precision 0.91). It misses attacks that do not address the poster as "you" ("this man is a walking joke"), bare insults ("moron") and dismissals.
  - On the real set, the remaining misses are name or handle jokes and quote-dunks without insult words. The optional Claude classifier closes most of that gap (14/16).
- **The real-set gains are optimistic.** Several v4 rules match the exact wording of replies v3 missed, so the v3 → v4 improvement shows the rules can fit this data, not that they generalize.

**Next steps.**
1. Two-reviewer validation of both label sets, with agreement reported.
2. A fresh real held-out set, collected after tuning and labeled before the labeler runs. This is the only test of large unseen swarms.
3. A team decision on whether 3–9-account swarms are in scope; if yes, redesign the volume gate and evaluate it on new data.
4. Let a crowd of mockers count without a direct-insult quota, and give the classifier the poster's name and handle.
5. Measure live API cost for v4 (and Claude token cost, if adopted), and replace the quadratic copy-paste matching.
6. Run the planned user study: detection accuracy says nothing about whether the labels reduce harm, and we make no such claim.
