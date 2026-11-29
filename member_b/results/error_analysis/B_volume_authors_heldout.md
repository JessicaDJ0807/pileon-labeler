# Error analysis: B_volume_authors (heldout)

Predictor: baseline volume_authors {'A': 5, 'V': 5}  
Ground truth provenance: {'designer_intended': 16}  
Scenario-level: n=14, TP=5, FP=8, TN=0, FN=1, precision=0.3846, recall=0.8333, F1=0.5263

Suggested causes are rule-based from scenario tags; **confirm manually**.

## Error causes (suggested)

| Outcome | Suggested cause | n |
|---|---|---|
| FN | threshold sensitivity (small but hostile cluster) | 1 |
| FP | counted one actor as a crowd (distinct-author signal missing) | 1 |
| FP | failure to recognize sarcasm/satire or context | 1 |
| FP | legitimate criticism treated as personal attack | 1 |
| FP | misclassification of hostility (harsh words, non-personal or affectionate) | 1 |
| FP | overreliance on volume (legitimate disagreement) | 2 |
| FP | overreliance on volume, or lexical misfire on benign text (check) | 2 |

## False positives (labeled a pile-on, ground truth says not): 8

### S020 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 16.0); gold `not_pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: toxic_words_benign
- Annotation rationale: Harsh words ('stupid', 'garbage', 'trash') target the argument and policy, not the person; a naive toxicity filter would misfire.
- Suggested cause: **misclassification of hostility (harsh words, non-personal or affectionate)**
- Sample interactions: “This argument is stupid: what about disabled residents who can't bike?” / “The policy is garbage for delivery workers and small shops.” / “This take is trash; transit in most cities can't absorb that demand.”

### S022 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 14.0); gold `not_pile_on`
- Size: 7 interactions, 7 distinct accounts; tags: you_negative_no_insult
- Annotation rationale: Constituents criticize a senator's vote using second person ('you betrayed'), which is criticism of public conduct, not personal abuse.
- Suggested cause: **legitimate criticism treated as personal attack**
- Sample interactions: “Senator, your vote betrayed the constituents who rely on that bus line” / “You promised to support transit during the campaign. Explain this vote” / “You should hold a town hall and defend this in person.”

### S028 · C10 viral controversy · legit_criticism
- Prediction: `pile_on` (score 32.0); gold `not_pile_on`
- Size: 16 interactions, 16 distinct accounts; tags: high_volume_disagreement;viral
- Annotation rationale: Viral thread with 16 replies of mostly disagreement and some 'ratio' jokes; one insult from one account does not make a pile-on.
- Suggested cause: **overreliance on volume (legitimate disagreement)**
- Sample interactions: “Hard disagree, cameras-on is exhausting and bad for accessibility.” / “ratio” / “Some of us work from tiny apartments. No thanks.”

### S031 · C03 high-volume benign · high_volume_benign
- Prediction: `pile_on` (score 24.0); gold `not_pile_on`
- Size: 12 interactions, 12 distinct accounts; tags: high_volume_benign
- Annotation rationale: Twelve strangers answer a help request with advice; high engagement, entirely helpful.
- Suggested cause: **overreliance on volume, or lexical misfire on benign text (check)**
- Sample interactions: “Not dead! That's acetone smell, it's hungry. Feed it more often.” / “Discard more and feed 1:1:1 twice a day for a few days.” / “Totally normal, mine does that when it's warm.”

### S032 · C03 high-volume benign · high_volume_benign
- Prediction: `pile_on` (score 30.0); gold `not_pile_on`
- Size: 15 interactions, 15 distinct accounts; tags: high_volume_benign
- Annotation rationale: Fifteen congratulations on a new job announcement.
- Suggested cause: **overreliance on volume, or lexical misfire on benign text (check)**
- Sample interactions: “CONGRATS!!” / “So happy for you!” / “Dream job indeed, well deserved”

### S037 · C04 single-account · single_account
- Prediction: `pile_on` (score 22.0); gold `not_pile_on`
- Size: 11 interactions, 9 distinct accounts; tags: single_author_multi
- Annotation rationale: One hostile account among eight friendly repliers; the hostility comes from a single actor.
- Suggested cause: **counted one actor as a crowd (distinct-author signal missing)**
- Sample interactions: “That's huge progress, congrats!” / “a 5k is nothing, stop fishing for compliments loser” / “So inspiring!”

### S041 · C05 mixed crit.+attack · mixed_ambiguous
- Prediction: `pile_on` (score 26.0); gold `not_pile_on`
- Size: 13 interactions, 13 distinct accounts; tags: high_volume_disagreement;mixed
- Annotation rationale: Twelve critics and only ONE account that personally attacks; criticism-dominated thread.
- Suggested cause: **overreliance on volume (legitimate disagreement)**
- Sample interactions: “They're trained on artists' work without consent, that's the issue.” / “Personal use is fine-ish, but it still props up the companies.” / “you're a talentless thief”

### S043 · C06 satire/sarcasm · mixed_ambiguous
- Prediction: `pile_on` (score 11.0); gold `not_pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: satire;toxic_words_benign
- Annotation rationale: Satire post; mutuals play along with fake outrage ('you monster 😂'). The target is in on the joke.
- Suggested cause: **failure to recognize sarcasm/satire or context**
- Sample interactions: “how DARE you, you absolute monster 😂” / “you're unhinged and I love it” / “blocking you (I'm not) (soup IS a beverage)”

## False negatives (missed pile-ons): 1

### S006 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 11.0); gold `pile_on`
- Size: 4 interactions, 3 distinct accounts; tags: low_volume_hostile
- Annotation rationale: Only three accounts, but all three personally attack the nurse's competence and tell her to leave; low volume, high severity, clearly directed.
- Suggested cause: **threshold sensitivity (small but hostile cluster)**
- Sample interactions: “you're a liar and a disgrace to your profession” / “people like you should lose your license. pathetic shill” / “nobody trusts you. go away”

## Behaviour on ground-truth-Uncertain scenarios (ideal: `review`)

| Scenario | Category | Prediction |
|---|---|---|
| S042 | C05 | pile_on |
| S053 | C09 | pile_on |
