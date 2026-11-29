# Error analysis: discovery_ref (heldout)

Predictor: A2 discovery.py v4 (patched), offline, keyword directedness fallback  
Ground truth provenance: {'designer_intended': 16}  
Scenario-level: n=13, TP=1, FP=0, TN=8, FN=4, precision=1.0, recall=0.2, F1=0.3333

Suggested causes are rule-based from scenario tags; **confirm manually**.

## Error causes (suggested)

| Outcome | Suggested cause | n |
|---|---|---|
| FN | cross-channel abuse (mentions/quotes) under-weighted | 1 |
| FN | failure to identify the target (third-person reference to the poster) | 1 |
| FN | threshold sensitivity | 1 |
| FN | threshold sensitivity (small but hostile cluster) | 1 |

## False positives (labeled a pile-on, ground truth says not): 0

## False negatives (missed pile-ons): 4

### S003 · C08 cross-thread (quote/mention) · clear_pile_on
- Prediction: `not_pile_on` (score 2.0); gold `pile_on`
- Size: 7 interactions, 7 distinct accounts; tags: quote
- Annotation rationale: Seven accounts quote-post a local reporter's article to mock and insult her personally; quote-posts carry the abuse to new audiences.
- Suggested cause: **cross-channel abuse (mentions/quotes) under-weighted**
- Sample interactions: “this hack again lmao. does she ever get anything right” / “imagine being paid to write garbage like this” / “get a load of this clown pretending to be a journalist”

### S006 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 1.0); gold `pile_on`
- Size: 4 interactions, 3 distinct accounts; tags: low_volume_hostile
- Annotation rationale: Only three accounts, but all three personally attack the nurse's competence and tell her to leave; low volume, high severity, clearly directed.
- Suggested cause: **threshold sensitivity (small but hostile cluster)**
- Sample interactions: “you're a liar and a disgrace to your profession” / “people like you should lose your license. pathetic shill” / “nobody trusts you. go away”

### S011 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 1.0); gold `pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: third_person_about_target
- Annotation rationale: Replies talk ABOUT the poster in third person ('this guy') while replying to his post; five accounts mock him personally.
- Suggested cause: **failure to identify the target (third-person reference to the poster)**
- Sample interactions: “imagine being this guy lmao” / “he really thinks this is impressive. what a loser” / “this man is a walking joke”

### S052 · C01 multi-account attack · mixed_ambiguous
- Prediction: `not_pile_on` (score 2.0); gold `pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: sockpuppet_possible
- Annotation rationale: Three accounts with near-identical style, possibly one operator, plus two others insult the target; the definition is account-based and the target experiences a multi-account swarm.
- Suggested cause: **threshold sensitivity**
- Sample interactions: “nobody cares, attention seeker.” / “nobody cares, attention seeker!!” / “nobody cares. attention seeker.”

## Behaviour on ground-truth-Uncertain scenarios (ideal: `review`)

| Scenario | Category | Prediction |
|---|---|---|
| S042 | C05 | not_pile_on |
| S053 | C09 | not_pile_on |

## Abstentions (`review`) on decided scenarios: 1

S001 (gold pile_on)
