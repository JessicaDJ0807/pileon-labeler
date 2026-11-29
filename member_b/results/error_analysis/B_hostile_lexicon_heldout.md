# Error analysis: B_hostile_lexicon (heldout)

Predictor: baseline hostile_lexicon {'H': 1}  
Ground truth provenance: {'designer_intended': 16}  
Scenario-level: n=14, TP=6, FP=3, TN=5, FN=0, precision=0.6667, recall=1.0, F1=0.8

Suggested causes are rule-based from scenario tags; **confirm manually**.

## Error causes (suggested)

| Outcome | Suggested cause | n |
|---|---|---|
| FP | counted one actor as a crowd (distinct-author signal missing) | 1 |
| FP | failure to recognize sarcasm/satire or context | 1 |
| FP | misclassification of hostility (harsh words, non-personal or affectionate) | 1 |

## False positives (labeled a pile-on, ground truth says not): 3

### S020 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 16.0); gold `not_pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: toxic_words_benign
- Annotation rationale: Harsh words ('stupid', 'garbage', 'trash') target the argument and policy, not the person; a naive toxicity filter would misfire.
- Suggested cause: **misclassification of hostility (harsh words, non-personal or affectionate)**
- Sample interactions: “This argument is stupid: what about disabled residents who can't bike?” / “The policy is garbage for delivery workers and small shops.” / “This take is trash; transit in most cities can't absorb that demand.”

### S037 · C04 single-account · single_account
- Prediction: `pile_on` (score 22.0); gold `not_pile_on`
- Size: 11 interactions, 9 distinct accounts; tags: single_author_multi
- Annotation rationale: One hostile account among eight friendly repliers; the hostility comes from a single actor.
- Suggested cause: **counted one actor as a crowd (distinct-author signal missing)**
- Sample interactions: “That's huge progress, congrats!” / “a 5k is nothing, stop fishing for compliments loser” / “So inspiring!”

### S043 · C06 satire/sarcasm · mixed_ambiguous
- Prediction: `pile_on` (score 11.0); gold `not_pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: satire;toxic_words_benign
- Annotation rationale: Satire post; mutuals play along with fake outrage ('you monster 😂'). The target is in on the joke.
- Suggested cause: **failure to recognize sarcasm/satire or context**
- Sample interactions: “how DARE you, you absolute monster 😂” / “you're unhinged and I love it” / “blocking you (I'm not) (soup IS a beverage)”

## False negatives (missed pile-ons): 0

## Behaviour on ground-truth-Uncertain scenarios (ideal: `review`)

| Scenario | Category | Prediction |
|---|---|---|
| S042 | C05 | pile_on |
| S053 | C09 | not_pile_on |
