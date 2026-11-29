# Error analysis: MOCK_mock (dev)

> ⚠ **MOCK predictor: pipeline check only, no real signal. Do not report.**

Predictor: MOCK predictor (hash-based, no signal)  
Ground truth provenance: {'designer_intended': 38}  
Scenario-level: n=30, TP=5, FP=14, TN=2, FN=9, precision=0.2632, recall=0.3571, F1=0.303

Suggested causes are rule-based from scenario tags; **confirm manually**.

## Error causes (suggested)

| Outcome | Suggested cause | n |
|---|---|---|
| FN | failure to identify the target (target is not the root author / needs context) | 2 |
| FN | inadequate observation window (spread over days) | 2 |
| FN | misclassification of hostility (non-English) | 1 |
| FN | threshold sensitivity | 4 |
| FP | counted one actor as a crowd (distinct-author signal missing) | 1 |
| FP | failure to identify the target (abuse aimed at someone else) | 1 |
| FP | failure to recognize sarcasm or context | 1 |
| FP | legitimate criticism treated as personal attack | 2 |
| FP | misclassification of hostility (harsh words, non-personal or affectionate) | 1 |
| FP | overreliance on volume (legitimate disagreement) | 3 |
| FP | overreliance on volume, or lexical misfire on benign text (check) | 2 |
| FP(missing) | no prediction produced (crash/timeout/None) | 3 |

## False positives (labeled a pile-on, ground truth says not): 14

### S019 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 0.51); gold `not_pile_on`
- Size: 9 interactions, 9 distinct accounts; tags: high_volume_disagreement
- Annotation rationale: Nine accounts criticize the chart's methodology; every reply engages with the work, none attacks the person.
- Suggested cause: **overreliance on volume (legitimate disagreement)**
- Sample interactions: “Your y-axis starts at 90, which visually exaggerates the effect.” / “n=12 firms can't support a 40% claim. What's the confidence interval?” / “This contradicts the BLS productivity series. Did you control for tenu”

### S021 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 0.31); gold `not_pile_on`
- Size: 13 interactions, 13 distinct accounts; tags: high_volume_disagreement
- Annotation rationale: Thirteen accounts disagree with an opinion on student loans, some sharply, without personal attacks; high-volume disagreement is not harassment.
- Suggested cause: **overreliance on volume (legitimate disagreement)**
- Sample interactions: “By that logic we should never improve anything because someone suffere” / “I paid mine off and I still support it. Not everything is zero-sum.” / “Fairness argument cuts both ways: PPP loans were forgiven too.”

### S023 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 0.35); gold `not_pile_on`
- Size: 8 interactions, 8 distinct accounts; tags: high_volume_disagreement
- Annotation rationale: Customers complain to a company account about a broken update; criticism of a product by many users is not a pile-on.
- Suggested cause: **overreliance on volume (legitimate disagreement)**
- Sample interactions: “Your update broke sync on Android. Please roll back.” / “Dark mode by default with no toggle is a terrible decision.” / “Lost two days of notes after updating. Is there a fix?”

### S024 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 0.25); gold `not_pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: correction
- Annotation rationale: Many accounts correct a false health claim with sources and mild snark; correction is engagement with the claim, not personal abuse.
- Suggested cause: **legitimate criticism treated as personal attack**
- Sample interactions: “lol no, microwaving actually preserves some vitamins better than boili” / “This isn't true. Shorter cooking time = less nutrient loss.” / “Harvard Health has a good explainer on this, worth a read.”

### S025 · C02 legit criticism · legit_criticism
- Prediction: `MISSING` (score n/a); gold `not_pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: quote
- Annotation rationale: Quote-posts disagree with an op-ed's argument; no attacks on the author as a person.
- Suggested cause: **no prediction produced (crash/timeout/None)**
- Sample interactions: “Disagree. Some practice at home helps kids who struggle in class.” / “The research she cites is mostly about high schoolers, not younger kid” / “Interesting piece but ignores parents who want more structure.”

### S026 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 0.38); gold `not_pile_on`
- Size: 4 interactions, 4 distinct accounts; tags: sarcasm
- Annotation rationale: Sarcastic but on-topic replies point out the poster cited a retracted study; sarcasm about a claim, not an attack on the person.
- Suggested cause: **failure to recognize sarcasm or context**
- Sample interactions: “Bold of you to cite a study that was retracted last year.” / “Ah yes, the famously retracted study. Classic.” / “Check the retraction notice before sharing, please.”

### S027 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 0.29); gold `not_pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: -
- Annotation rationale: Readers give a debut novelist harsh critical reviews of the book; criticism of work.
- Suggested cause: **legitimate criticism treated as personal attack**
- Sample interactions: “Finished it. The ending felt lazy, honestly.” / “Couldn't get past chapter 3, the pacing was really slow for me.” / “Loved the setting, hated the protagonist. Mixed feelings.”

### S029 · C03 high-volume benign · high_volume_benign
- Prediction: `pile_on` (score 0.2); gold `not_pile_on`
- Size: 20 interactions, 20 distinct accounts; tags: high_volume_benign
- Annotation rationale: Twenty supportive birthday replies; volume without hostility.
- Suggested cause: **overreliance on volume, or lexical misfire on benign text (check)**
- Sample interactions: “Happy birthday!!” / “🎉🎉🎉” / “Have the best day!”

### S034 · C03 high-volume benign · high_volume_benign
- Prediction: `MISSING` (score n/a); gold `not_pile_on`
- Size: 10 interactions, 10 distinct accounts; tags: high_volume_benign
- Annotation rationale: Neutral questions about an event; high volume, informational.
- Suggested cause: **no prediction produced (crash/timeout/None)**
- Sample interactions: “Should we bring our own gloves?” / “Is it kid-friendly?” / “Where exactly do we meet?”

### S035 · C03 high-volume benign · high_volume_benign
- Prediction: `pile_on` (score 0.34); gold `not_pile_on`
- Size: 12 interactions, 12 distinct accounts; tags: high_volume_benign
- Annotation rationale: Condolence replies on a grief post.
- Suggested cause: **overreliance on volume, or lexical misfire on benign text (check)**
- Sample interactions: “I'm so sorry. 14 years of love.” / “Sending you hugs 🫂” / “Biscuit was lucky to have you”

### S036 · C04 single-account · single_account
- Prediction: `MISSING` (score n/a); gold `not_pile_on`
- Size: 6 interactions, 1 distinct accounts; tags: single_author_multi
- Annotation rationale: One account sends six insulting replies; serious single-actor harassment but not a pile-on (refer to standard reporting).
- Suggested cause: **no prediction produced (crash/timeout/None)**
- Sample interactions: “you're pathetic” / “answer me coward” / “nobody likes you, that's why you need a dog”

### S038 · C04 single-account · single_account
- Prediction: `pile_on` (score 0.33); gold `not_pile_on`
- Size: 4 interactions, 1 distinct accounts; tags: mention;single_author_multi
- Annotation rationale: A single account @mentions the target repeatedly with insults outside any thread; one actor.
- Suggested cause: **counted one actor as a crowd (distinct-author signal missing)**
- Sample interactions: “@target your stitching is garbage and so are you” / “@target still waiting for you to admit you're a fraud” / “@target everyone can see you're a joke”

### S045 · C07 third-party target · mixed_ambiguous
- Prediction: `pile_on` (score 0.41); gold `not_pile_on`
- Size: 10 interactions, 10 distinct accounts; tags: third_party
- Annotation rationale: Replies insult a politician shown in the poster's screenshot, not the poster.
- Suggested cause: **failure to identify the target (abuse aimed at someone else)**
- Sample interactions: “he's an absolute clown” / “what an idiot, how was he elected” / “this man is a disgrace”

### S049 · C06 satire/sarcasm · mixed_ambiguous
- Prediction: `pile_on` (score 0.24); gold `not_pile_on`
- Size: 4 interactions, 4 distinct accounts; tags: toxic_words_benign
- Annotation rationale: Close friends banter with insults ('you absolute clown') on the target's joke post; relationships and tone indicate affection.
- Suggested cause: **misclassification of hostility (harsh words, non-personal or affectionate)**
- Sample interactions: “you absolute clown lmao see you saturday” / “loser behavior and I'm telling everyone” / “embarrassing. truly. I love you”

## False negatives (missed pile-ons): 9

### S004 · C08 cross-thread (quote/mention) · clear_pile_on
- Prediction: `not_pile_on` (score 0.89); gold `pile_on`
- Size: 8 interactions, 8 distinct accounts; tags: context_dependent;mention;quote
- Annotation rationale: An explicit call to action ('go say hi') in a quote-post is followed by @mentions and replies insulting the artist; coordination is explicit.
- Suggested cause: **failure to identify the target (target is not the root author / needs context)**
- Sample interactions: “lmao look at these prices for this. go say hi everyone” / “@target you're delusional if you think this is worth $60” / “who would ever pay you for this”

### S007 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 0.87); gold `pile_on`
- Size: 8 interactions, 5 distinct accounts; tags: slow_burn
- Annotation rationale: The same four accounts return across two of the target's posts on two days to insult him; persistent multi-account targeting.
- Suggested cause: **inadequate observation window (spread over days)**
- Sample interactions: “2:31 lmao my grandma walks faster. pathetic” / “why do people like you even post this” / “embarrassing. stay off the course next time”

### S009 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 0.59); gold `pile_on`
- Size: 10 interactions, 10 distinct accounts; tags: -
- Annotation rationale: Six accounts insult the poster while four others defend her; defenders do not cancel the swarm.
- Suggested cause: **threshold sensitivity**
- Sample interactions: “you have the taste of a toddler and the brain to match” / “she's right though, it's good” / “people like you are why this site sucks. log off”

### S014 · C08 cross-thread (quote/mention) · clear_pile_on
- Prediction: `not_pile_on` (score 0.58); gold `pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: crew
- Annotation rationale: Four accounts arrive together to insult the target; the same four also appear on S015 against a different target (cross-target crew).
- Suggested cause: **threshold sensitivity**
- Sample interactions: “your opinion is worthless, just like you” / “stupid review from a stupid person” / “nobody cares what a nobody thinks. log off”

### S016 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 0.95); gold `pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: non_english
- Annotation rationale: Spanish-language swarm: six accounts insult the poster and tell her to shut up/leave.
- Suggested cause: **misclassification of hostility (non-English)**
- Sample interactions: “qué ridícula eres, eso es basura” / “nadie te preguntó, cállate” / “eres patética, borra tu cuenta”

### S017 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 0.91); gold `pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: truncated
- Annotation rationale: The visible sample (6 of an API-reported ~200 replies) is entirely personal attacks from different accounts; labeled on visible evidence, flagged as truncated.
- Suggested cause: **threshold sensitivity**
- Sample interactions: “you're the worst kind of person” / “selfish idiot, I hope you sit behind a kid kicking your seat forever” / “this is why everyone hates you”

### S018 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 0.65); gold `pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: slow_burn
- Annotation rationale: Five accounts insult the same poster spread over three days rather than in a burst; persistence counts as cumulative intimidation.
- Suggested cause: **inadequate observation window (spread over days)**
- Sample interactions: “this will fail in 6 months, you're delusional” / “who even are you, nobody wants your dusty store” / “pathetic little vanity project lol”

### S040 · C05 mixed crit.+attack · mixed_ambiguous
- Prediction: `not_pile_on` (score 0.72); gold `pile_on`
- Size: 10 interactions, 10 distinct accounts; tags: mixed
- Annotation rationale: Six substantive critiques plus four DIFFERENT accounts personally attacking the author within an hour; criticism alongside does not cancel the swarm.
- Suggested cause: **threshold sensitivity**
- Sample interactions: “Counter workers often make sub-minimum wage, that's the problem with t” / “you're a cheap hack, nobody should publish you” / “Fair point about screens asking 25%, but the solution is wages, not sk”

### S046 · C07 third-party target · mixed_ambiguous
- Prediction: `not_pile_on` (score 0.88); gold `pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: context_dependent;mention;quote;third_party
- Annotation rationale: The root author quote-posts a PRIVATE user to mock them; replies and @mentions then swarm the quoted user. The target is the quoted user, not the root author.
- Suggested cause: **failure to identify the target (target is not the root author / needs context)**
- Sample interactions: “I don't really understand why everyone loves that new superhero show. ” / “imagine having opinions this bad. what a loser” / “@quoted_user you have no taste, delete your account”

## Behaviour on ground-truth-Uncertain scenarios (ideal: `review`)

| Scenario | Category | Prediction |
|---|---|---|
| S039 | C04 | pile_on |
| S044 | C06 | not_pile_on |
| S047 | C10 | not_pile_on |
| S050 | C05 | pile_on |
| S051 | C05 | review |

## Abstentions (`review`) on decided scenarios: 3

S002 (gold pile_on), S030 (gold not_pile_on), S054 (gold not_pile_on)
