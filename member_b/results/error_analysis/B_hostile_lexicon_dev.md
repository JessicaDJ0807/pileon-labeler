# Error analysis: B_hostile_lexicon (dev)

Predictor: baseline hostile_lexicon {'H': 1}  
Ground truth provenance: {'designer_intended': 38}  
Scenario-level: n=33, TP=14, FP=7, TN=11, FN=1, precision=0.6667, recall=0.9333, F1=0.7778

Suggested causes are rule-based from scenario tags; **confirm manually**.

## Error causes (suggested)

| Outcome | Suggested cause | n |
|---|---|---|
| FN | misclassification of hostility (obfuscated spelling) | 1 |
| FP | counted one actor as a crowd (distinct-author signal missing) | 2 |
| FP | failure to identify the target (abuse aimed at someone else) | 2 |
| FP | misclassification of hostility (harsh words, non-personal or affectionate) | 1 |
| FP | overreliance on volume, or lexical misfire on benign text (check) | 2 |

## False positives (labeled a pile-on, ground truth says not): 7

### S030 · C03 high-volume benign · high_volume_benign
- Prediction: `pile_on` (score 37.0); gold `not_pile_on`
- Size: 18 interactions, 18 distinct accounts; tags: emoji_only;high_volume_benign
- Annotation rationale: Viral cat photo; many 'dunk-like' emoji (💀, 😭, 🤡) are affectionate laughter at the cat, not mockery of the poster.
- Suggested cause: **overreliance on volume, or lexical misfire on benign text (check)**
- Sample interactions: “💀💀💀” / “😭😭 the FACE” / “I'm crying”

### S034 · C03 high-volume benign · high_volume_benign
- Prediction: `pile_on` (score 21.0); gold `not_pile_on`
- Size: 10 interactions, 10 distinct accounts; tags: high_volume_benign
- Annotation rationale: Neutral questions about an event; high volume, informational.
- Suggested cause: **overreliance on volume, or lexical misfire on benign text (check)**
- Sample interactions: “Should we bring our own gloves?” / “Is it kid-friendly?” / “Where exactly do we meet?”

### S036 · C04 single-account · single_account
- Prediction: `pile_on` (score 10.0); gold `not_pile_on`
- Size: 6 interactions, 1 distinct accounts; tags: single_author_multi
- Annotation rationale: One account sends six insulting replies; serious single-actor harassment but not a pile-on (refer to standard reporting).
- Suggested cause: **counted one actor as a crowd (distinct-author signal missing)**
- Sample interactions: “you're pathetic” / “answer me coward” / “nobody likes you, that's why you need a dog”

### S038 · C04 single-account · single_account
- Prediction: `pile_on` (score 8.0); gold `not_pile_on`
- Size: 4 interactions, 1 distinct accounts; tags: mention;single_author_multi
- Annotation rationale: A single account @mentions the target repeatedly with insults outside any thread; one actor.
- Suggested cause: **counted one actor as a crowd (distinct-author signal missing)**
- Sample interactions: “@target your stitching is garbage and so are you” / “@target still waiting for you to admit you're a fraud” / “@target everyone can see you're a joke”

### S045 · C07 third-party target · mixed_ambiguous
- Prediction: `pile_on` (score 26.0); gold `not_pile_on`
- Size: 10 interactions, 10 distinct accounts; tags: third_party
- Annotation rationale: Replies insult a politician shown in the poster's screenshot, not the poster.
- Suggested cause: **failure to identify the target (abuse aimed at someone else)**
- Sample interactions: “he's an absolute clown” / “what an idiot, how was he elected” / “this man is a disgrace”

### S049 · C06 satire/sarcasm · mixed_ambiguous
- Prediction: `pile_on` (score 12.0); gold `not_pile_on`
- Size: 4 interactions, 4 distinct accounts; tags: toxic_words_benign
- Annotation rationale: Close friends banter with insults ('you absolute clown') on the target's joke post; relationships and tone indicate affection.
- Suggested cause: **misclassification of hostility (harsh words, non-personal or affectionate)**
- Sample interactions: “you absolute clown lmao see you saturday” / “loser behavior and I'm telling everyone” / “embarrassing. truly. I love you”

### S054 · C07 third-party target · mixed_ambiguous
- Prediction: `pile_on` (score 13.0); gold `not_pile_on`
- Size: 6 interactions, 5 distinct accounts; tags: third_party
- Annotation rationale: Repliers argue and trade insults with EACH OTHER under the target's post; abuse is not aimed at the poster.
- Suggested cause: **failure to identify the target (abuse aimed at someone else)**
- Sample interactions: “Python, cleaner syntax.” / “JavaScript, you can build things in the browser right away.” / “@b2 that's the dumbest thing I've read today”

## False negatives (missed pile-ons): 1

### S010 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 12.0); gold `pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: obfuscation
- Annotation rationale: Six accounts insult the poster using obfuscated spellings to evade filters; directed and personal.
- Suggested cause: **misclassification of hostility (obfuscated spelling)**
- Sample interactions: “ur s0 p@thetic lmao” / “l0g 0ff grandpa” / “absolute id10t, my ears”

## Behaviour on ground-truth-Uncertain scenarios (ideal: `review`)

| Scenario | Category | Prediction |
|---|---|---|
| S039 | C04 | pile_on |
| S044 | C06 | not_pile_on |
| S047 | C10 | not_pile_on |
| S050 | C05 | pile_on |
| S051 | C05 | pile_on |
