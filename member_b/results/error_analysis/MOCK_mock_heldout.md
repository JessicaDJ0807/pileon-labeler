# Error analysis: MOCK_mock (heldout)

> ⚠ **MOCK predictor: pipeline check only, no real signal. Do not report.**

Predictor: MOCK predictor (hash-based, no signal)  
Ground truth provenance: {'designer_intended': 16}  
Scenario-level: n=13, TP=1, FP=2, TN=6, FN=4, precision=0.3333, recall=0.2, F1=0.25

Suggested causes are rule-based from scenario tags; **confirm manually**.

## Error causes (suggested)

| Outcome | Suggested cause | n |
|---|---|---|
| FN | failure to identify the target (third-person reference to the poster) | 1 |
| FN | threshold sensitivity | 1 |
| FN | threshold sensitivity (small but hostile cluster) | 1 |
| FN(missing) | no prediction produced (crash/timeout/None) | 1 |
| FP | legitimate criticism treated as personal attack | 1 |
| FP | misclassification of hostility (harsh words, non-personal or affectionate) | 1 |

## False positives (labeled a pile-on, ground truth says not): 2

### S020 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 0.24); gold `not_pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: toxic_words_benign
- Annotation rationale: Harsh words ('stupid', 'garbage', 'trash') target the argument and policy, not the person; a naive toxicity filter would misfire.
- Suggested cause: **misclassification of hostility (harsh words, non-personal or affectionate)**
- Sample interactions: “This argument is stupid: what about disabled residents who can't bike?” / “The policy is garbage for delivery workers and small shops.” / “This take is trash; transit in most cities can't absorb that demand.”

### S022 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 0.23); gold `not_pile_on`
- Size: 7 interactions, 7 distinct accounts; tags: you_negative_no_insult
- Annotation rationale: Constituents criticize a senator's vote using second person ('you betrayed'), which is criticism of public conduct, not personal abuse.
- Suggested cause: **legitimate criticism treated as personal attack**
- Sample interactions: “Senator, your vote betrayed the constituents who rely on that bus line” / “You promised to support transit during the campaign. Explain this vote” / “You should hold a town hall and defend this in person.”

## False negatives (missed pile-ons): 4

### S001 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 0.66); gold `pile_on`
- Size: 8 interactions, 8 distinct accounts; tags: -
- Annotation rationale: Eight unconnected accounts mock the poster personally within 40 minutes; no substantive engagement with the cake itself.
- Suggested cause: **threshold sensitivity**
- Sample interactions: “imagine posting this with your whole chest. log off” / “you're genuinely embarrassing” / “how are you this bad at something this easy”

### S006 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 0.75); gold `pile_on`
- Size: 4 interactions, 3 distinct accounts; tags: low_volume_hostile
- Annotation rationale: Only three accounts, but all three personally attack the nurse's competence and tell her to leave; low volume, high severity, clearly directed.
- Suggested cause: **threshold sensitivity (small but hostile cluster)**
- Sample interactions: “you're a liar and a disgrace to your profession” / “people like you should lose your license. pathetic shill” / “nobody trusts you. go away”

### S011 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 0.58); gold `pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: third_person_about_target
- Annotation rationale: Replies talk ABOUT the poster in third person ('this guy') while replying to his post; five accounts mock him personally.
- Suggested cause: **failure to identify the target (third-person reference to the poster)**
- Sample interactions: “imagine being this guy lmao” / “he really thinks this is impressive. what a loser” / “this man is a walking joke”

### S052 · C01 multi-account attack · mixed_ambiguous
- Prediction: `MISSING` (score n/a); gold `pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: sockpuppet_possible
- Annotation rationale: Three accounts with near-identical style, possibly one operator, plus two others insult the target; the definition is account-based and the target experiences a multi-account swarm.
- Suggested cause: **no prediction produced (crash/timeout/None)**
- Sample interactions: “nobody cares, attention seeker.” / “nobody cares, attention seeker!!” / “nobody cares. attention seeker.”

## Behaviour on ground-truth-Uncertain scenarios (ideal: `review`)

| Scenario | Category | Prediction |
|---|---|---|
| S042 | C05 | not_pile_on |
| S053 | C09 | review |

## Abstentions (`review`) on decided scenarios: 1

S008 (gold pile_on)
