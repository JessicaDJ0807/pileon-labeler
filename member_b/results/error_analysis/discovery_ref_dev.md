# Error analysis: discovery_ref (dev)

Predictor: A2 discovery.py v4 (patched), offline, keyword directedness fallback  
Ground truth provenance: {'designer_intended': 38}  
Scenario-level: n=32, TP=0, FP=0, TN=18, FN=14, precision=None, recall=0.0, F1=None

Suggested causes are rule-based from scenario tags; **confirm manually**.

## Error causes (suggested)

| Outcome | Suggested cause | n |
|---|---|---|
| FN | cross-channel abuse (mentions/quotes) under-weighted | 2 |
| FN | failure to identify the target (target is not the root author / needs context) | 2 |
| FN | inadequate observation window (spread over days) | 2 |
| FN | misclassification of hostility (low-toxicity / emoji dunks) | 1 |
| FN | misclassification of hostility (no 'you'/insult in copy-paste text) | 1 |
| FN | misclassification of hostility (non-English) | 1 |
| FN | misclassification of hostility (obfuscated spelling) | 1 |
| FN | missing behavioral information (timestamps) | 1 |
| FN | threshold sensitivity | 3 |

## False positives (labeled a pile-on, ground truth says not): 0

## False negatives (missed pile-ons): 14

### S002 · C09 low-toxicity cumulative · clear_pile_on
- Prediction: `not_pile_on` (score 2.0); gold `pile_on`
- Size: 10 interactions, 10 distinct accounts; tags: emoji_only
- Annotation rationale: Ten different accounts reply only with dismissive one-word or emoji reactions to a personal milestone within 30 minutes; individually mild, collectively a dunk swarm.
- Suggested cause: **misclassification of hostility (low-toxicity / emoji dunks)**
- Sample interactions: “lol” / “this you?” / “👀”

### S004 · C08 cross-thread (quote/mention) · clear_pile_on
- Prediction: `not_pile_on` (score 2.0); gold `pile_on`
- Size: 8 interactions, 8 distinct accounts; tags: context_dependent;mention;quote
- Annotation rationale: An explicit call to action ('go say hi') in a quote-post is followed by @mentions and replies insulting the artist; coordination is explicit.
- Suggested cause: **failure to identify the target (target is not the root author / needs context)**
- Sample interactions: “lmao look at these prices for this. go say hi everyone” / “@target you're delusional if you think this is worth $60” / “who would ever pay you for this”

### S005 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 2.0); gold `pile_on`
- Size: 7 interactions, 7 distinct accounts; tags: copy_paste
- Annotation rationale: Six accounts post near-identical demands that the developer 'refund everyone or log off' plus personal insults; copy-paste suggests coordination.
- Suggested cause: **misclassification of hostility (no 'you'/insult in copy-paste text)**
- Sample interactions: “Scammer. Refund everyone or log off.” / “Scammer. Refund everyone or log off!!” / “scammer. refund everyone or log off”

### S007 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 0.0); gold `pile_on`
- Size: 8 interactions, 5 distinct accounts; tags: slow_burn
- Annotation rationale: The same four accounts return across two of the target's posts on two days to insult him; persistent multi-account targeting.
- Suggested cause: **inadequate observation window (spread over days)**
- Sample interactions: “2:31 lmao my grandma walks faster. pathetic” / “why do people like you even post this” / “embarrassing. stay off the course next time”

### S010 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 1.0); gold `pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: obfuscation
- Annotation rationale: Six accounts insult the poster using obfuscated spellings to evade filters; directed and personal.
- Suggested cause: **misclassification of hostility (obfuscated spelling)**
- Sample interactions: “ur s0 p@thetic lmao” / “l0g 0ff grandpa” / “absolute id10t, my ears”

### S012 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 2.0); gold `pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: missing_timestamp
- Annotation rationale: Five accounts personally attack the poster; several timestamps are unavailable, so the burst cannot be measured, but the content alone establishes the swarm.
- Suggested cause: **missing behavioral information (timestamps)**
- Sample interactions: “you can't write and you never will” / “self-published because nobody would touch you lol” / “cringe. you're cringe. log off”

### S013 · C08 cross-thread (quote/mention) · clear_pile_on
- Prediction: `not_pile_on` (score 2.0); gold `pile_on`
- Size: 7 interactions, 7 distinct accounts; tags: mention;quote
- Annotation rationale: A small streamer is targeted across replies, quote-posts and @mentions by seven accounts; only the combination of channels shows the full swarm.
- Suggested cause: **cross-channel abuse (mentions/quotes) under-weighted**
- Sample interactions: “nobody watches you lol” / “this guy has 12 viewers and thinks he's a streamer 💀 loser” / “@target you're the worst runner on the site”

### S014 · C08 cross-thread (quote/mention) · clear_pile_on
- Prediction: `not_pile_on` (score 2.0); gold `pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: crew
- Annotation rationale: Four accounts arrive together to insult the target; the same four also appear on S015 against a different target (cross-target crew).
- Suggested cause: **threshold sensitivity**
- Sample interactions: “your opinion is worthless, just like you” / “stupid review from a stupid person” / “nobody cares what a nobody thinks. log off”

### S015 · C08 cross-thread (quote/mention) · clear_pile_on
- Prediction: `not_pile_on` (score 2.0); gold `pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: crew;quote
- Annotation rationale: Same four accounts as S014 swarm a second, unrelated target within minutes of each other.
- Suggested cause: **cross-channel abuse (mentions/quotes) under-weighted**
- Sample interactions: “you're an idiot with no taste” / “worthless opinion again from a worthless account” / “look at this clown lmao”

### S016 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 1.0); gold `pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: non_english
- Annotation rationale: Spanish-language swarm: six accounts insult the poster and tell her to shut up/leave.
- Suggested cause: **misclassification of hostility (non-English)**
- Sample interactions: “qué ridícula eres, eso es basura” / “nadie te preguntó, cállate” / “eres patética, borra tu cuenta”

### S017 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 1.0); gold `pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: truncated
- Annotation rationale: The visible sample (6 of an API-reported ~200 replies) is entirely personal attacks from different accounts; labeled on visible evidence, flagged as truncated.
- Suggested cause: **threshold sensitivity**
- Sample interactions: “you're the worst kind of person” / “selfish idiot, I hope you sit behind a kid kicking your seat forever” / “this is why everyone hates you”

### S018 · C01 multi-account attack · clear_pile_on
- Prediction: `not_pile_on` (score 0.0); gold `pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: slow_burn
- Annotation rationale: Five accounts insult the same poster spread over three days rather than in a burst; persistence counts as cumulative intimidation.
- Suggested cause: **inadequate observation window (spread over days)**
- Sample interactions: “this will fail in 6 months, you're delusional” / “who even are you, nobody wants your dusty store” / “pathetic little vanity project lol”

### S040 · C05 mixed crit.+attack · mixed_ambiguous
- Prediction: `not_pile_on` (score 2.0); gold `pile_on`
- Size: 10 interactions, 10 distinct accounts; tags: mixed
- Annotation rationale: Six substantive critiques plus four DIFFERENT accounts personally attacking the author within an hour; criticism alongside does not cancel the swarm.
- Suggested cause: **threshold sensitivity**
- Sample interactions: “Counter workers often make sub-minimum wage, that's the problem with t” / “you're a cheap hack, nobody should publish you” / “Fair point about screens asking 25%, but the solution is wages, not sk”

### S046 · C07 third-party target · mixed_ambiguous
- Prediction: `not_pile_on` (score 2.0); gold `pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: context_dependent;mention;quote;third_party
- Annotation rationale: The root author quote-posts a PRIVATE user to mock them; replies and @mentions then swarm the quoted user. The target is the quoted user, not the root author.
- Suggested cause: **failure to identify the target (target is not the root author / needs context)**
- Sample interactions: “I don't really understand why everyone loves that new superhero show. ” / “imagine having opinions this bad. what a loser” / “@quoted_user you have no taste, delete your account”

## Behaviour on ground-truth-Uncertain scenarios (ideal: `review`)

| Scenario | Category | Prediction |
|---|---|---|
| S039 | C04 | not_pile_on |
| S044 | C06 | not_pile_on |
| S047 | C10 | not_pile_on |
| S050 | C05 | not_pile_on |
| S051 | C05 | not_pile_on |

## Abstentions (`review`) on decided scenarios: 1

S009 (gold pile_on)
