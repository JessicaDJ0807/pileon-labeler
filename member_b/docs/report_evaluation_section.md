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
- *Synthetic set:* scenarios and intended labels written with AI assistance, including an explicit *Uncertain* class.
- **Human review (one reviewer).** An AI pass (Claude) first suggested a label with a one-line reason for every item. One team member then checked each item, without seeing the original draft labels or model predictions, and confirmed or changed it; the reviewer's decision is final.
  - *Real set:* 59 posts were reviewed: all 24 conversation-level decisions, all drafted positives, all borderline rows and the hardest negatives. The reviewer agreed with the original AI-assisted draft on 92% of conversations and 83% of replies. 8 labels changed: one conversation became a pile-on and one became *uncertain*. The other 205 rows (all drafted negatives) were not re-reviewed.
  - *Synthetic held-out set:* all 16 scenarios were reviewed; 1 label changed.
  - **Limitations:** with a single reviewer there is no inter-annotator agreement. Because the reviewer confirmed AI suggestions, the labels are not independent of AI judgment.
  - **LLM cross-check:** four Claude models labeled the same items blind. LLM-to-LLM agreement (Fleiss' κ) was 0.64 on conversations, 0.39 on replies and 0.81 on synthetic scenarios; low-agreement items were prioritized. This is agreement between models, not between people.

**Why this evaluation fits a pile-on labeler.**
- A pile-on is a property of a *conversation*: one "lol" is harmless, while ten strangers posting "lol" at a person's milestone are not. So the primary unit is the conversation (the target post's `potential-pile-on` label), and reply-level labels are scored separately.
- Positives are rare (7.6% of real rows): a labeler that labels nothing scores 92% accuracy. We therefore report per-label precision and recall with Wilson 95% intervals rather than accuracy, and count conversations, not posts. The 264 real rows are only 24 independent conversations.

**What we ran.**
- The final labeler (v4, local NLI model, default thresholds), in replay mode with recorded API responses. No labels were emitted.
- On the held-out set, we converted each scenario into the labeler's replay format and ran the unmodified labeler.
- Baselines (volume, distinct authors, hostile keywords) were tuned only on the synthetic development split.

## 4. Results

All numbers below use the **human-reviewed labels**. *Uncertain* items are excluded.

| | Pile-on posts caught | Attacking replies caught | False positives |
|---|---|---|---|
| Real set, v3 (earlier iteration) | 3/5 | 3–4/17 | 3–4 replies |
| **Real set, v4 (final, default)** | **4/5** (95% CI 0.38–0.96) | **9–10/17** (≈0.31–0.78) | **0–1** |
| Real set, v4 with optional Claude classifier¹ | 4/5 | 13–14/17 | 0–1 |
| **Synthetic held-out, v4** | **0/6** (0.00–0.39) | 0/36 | **0/9** |
| Synthetic held-out, hostile-keyword baseline | 6/6 | – | 4/9 |
| Synthetic held-out, volume baseline | 5/6 | – | 9/9 |

¹Answers replayed from a saved cache; not tested on held-out data, and cost not measured.

- **Where the ranges come from:** Member A's per-row predictions are unavailable. Each changed row's prediction was deduced from the per-case-type counts, except one reply (the profane critique that review moved to "not an attack"), whose prediction can't be deduced. Hence ranges like 9–10/17.
- **Against the original draft labels,** v4 scored 4/4 posts and 10/16 replies with 0 false positives. Review added one pile-on conversation that every version misses: a heated political argument with only about a dozen strangers.
- **The real-set rows are in-sample:** v4's thresholds and rules were tuned on these 24 conversations.

**Cost** (Apple M5 Pro, replay):
- loading the NLI model ≈ 4 s;
- ≈ 0.3 s per held-out conversation, and 0.78 s per real post on average (p95 5.4 s);
- ≈ 0.6–0.8 GB peak memory.

The labeler's copy-paste check grows quadratically: about 3 s for a 250-reply thread and 76 s for 1,000 replies. [TEAM: add live-run API calls and KB per post for the current version once measured. The existing live run used older code.]

## 5. Analysis and next steps

**Why it performed this way.**
- **Policy scope, not the model, explains the held-out result.** v4 never labels a thread with fewer than 10 replies+quotes or fewer than about 10 attackers ("five attackers is an argument, not a swarm").
  - Every held-out pile-on we wrote involves 3–10 accounts, so all were skipped. One public-figure swarm was 60% abusive but had only about 6 attackers, so it went to human review.
  - The same rule explains the one real conversation the reviewed labels add and every version misses: a heated political argument in which only about a dozen strangers took part.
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
