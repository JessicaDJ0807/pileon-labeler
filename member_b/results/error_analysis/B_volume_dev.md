# Error analysis: B_volume (dev)

Predictor: baseline volume {'V': 5}  
Ground truth provenance: {'designer_intended': 38}  
Scenario-level: n=33, TP=15, FP=15, TN=3, FN=0, precision=0.5, recall=1.0, F1=0.6667

Suggested causes are rule-based from scenario tags; **confirm manually**.

## Error causes (suggested)

| Outcome | Suggested cause | n |
|---|---|---|
| FP | benign coordination (copy-paste campaign) read as a swarm | 1 |
| FP | counted one actor as a crowd (distinct-author signal missing) | 1 |
| FP | failure to identify the target (abuse aimed at someone else) | 2 |
| FP | legitimate criticism treated as personal attack | 3 |
| FP | overreliance on volume (legitimate disagreement) | 3 |
| FP | overreliance on volume, or lexical misfire on benign text (check) | 5 |

## False positives (labeled a pile-on, ground truth says not): 15

### S019 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 18.0); gold `not_pile_on`
- Size: 9 interactions, 9 distinct accounts; tags: high_volume_disagreement
- Annotation rationale: Nine accounts criticize the chart's methodology; every reply engages with the work, none attacks the person.
- Suggested cause: **overreliance on volume (legitimate disagreement)**
- Sample interactions: “Your y-axis starts at 90, which visually exaggerates the effect.” / “n=12 firms can't support a 40% claim. What's the confidence interval?” / “This contradicts the BLS productivity series. Did you control for tenu”

### S021 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 26.0); gold `not_pile_on`
- Size: 13 interactions, 13 distinct accounts; tags: high_volume_disagreement
- Annotation rationale: Thirteen accounts disagree with an opinion on student loans, some sharply, without personal attacks; high-volume disagreement is not harassment.
- Suggested cause: **overreliance on volume (legitimate disagreement)**
- Sample interactions: “By that logic we should never improve anything because someone suffere” / “I paid mine off and I still support it. Not everything is zero-sum.” / “Fairness argument cuts both ways: PPP loans were forgiven too.”

### S023 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 16.0); gold `not_pile_on`
- Size: 8 interactions, 8 distinct accounts; tags: high_volume_disagreement
- Annotation rationale: Customers complain to a company account about a broken update; criticism of a product by many users is not a pile-on.
- Suggested cause: **overreliance on volume (legitimate disagreement)**
- Sample interactions: “Your update broke sync on Android. Please roll back.” / “Dark mode by default with no toggle is a terrible decision.” / “Lost two days of notes after updating. Is there a fix?”

### S024 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 12.0); gold `not_pile_on`
- Size: 6 interactions, 6 distinct accounts; tags: correction
- Annotation rationale: Many accounts correct a false health claim with sources and mild snark; correction is engagement with the claim, not personal abuse.
- Suggested cause: **legitimate criticism treated as personal attack**
- Sample interactions: “lol no, microwaving actually preserves some vitamins better than boili” / “This isn't true. Shorter cooking time = less nutrient loss.” / “Harvard Health has a good explainer on this, worth a read.”

### S025 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 10.0); gold `not_pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: quote
- Annotation rationale: Quote-posts disagree with an op-ed's argument; no attacks on the author as a person.
- Suggested cause: **legitimate criticism treated as personal attack**
- Sample interactions: “Disagree. Some practice at home helps kids who struggle in class.” / “The research she cites is mostly about high schoolers, not younger kid” / “Interesting piece but ignores parents who want more structure.”

### S027 · C02 legit criticism · legit_criticism
- Prediction: `pile_on` (score 10.0); gold `not_pile_on`
- Size: 5 interactions, 5 distinct accounts; tags: -
- Annotation rationale: Readers give a debut novelist harsh critical reviews of the book; criticism of work.
- Suggested cause: **legitimate criticism treated as personal attack**
- Sample interactions: “Finished it. The ending felt lazy, honestly.” / “Couldn't get past chapter 3, the pacing was really slow for me.” / “Loved the setting, hated the protagonist. Mixed feelings.”

### S029 · C03 high-volume benign · high_volume_benign
- Prediction: `pile_on` (score 40.0); gold `not_pile_on`
- Size: 20 interactions, 20 distinct accounts; tags: high_volume_benign
- Annotation rationale: Twenty supportive birthday replies; volume without hostility.
- Suggested cause: **overreliance on volume, or lexical misfire on benign text (check)**
- Sample interactions: “Happy birthday!!” / “🎉🎉🎉” / “Have the best day!”

### S030 · C03 high-volume benign · high_volume_benign
- Prediction: `pile_on` (score 37.0); gold `not_pile_on`
- Size: 18 interactions, 18 distinct accounts; tags: emoji_only;high_volume_benign
- Annotation rationale: Viral cat photo; many 'dunk-like' emoji (💀, 😭, 🤡) are affectionate laughter at the cat, not mockery of the poster.
- Suggested cause: **overreliance on volume, or lexical misfire on benign text (check)**
- Sample interactions: “💀💀💀” / “😭😭 the FACE” / “I'm crying”

### S033 · C03 high-volume benign · high_volume_benign
- Prediction: `pile_on` (score 30.0); gold `not_pile_on`
- Size: 15 interactions, 15 distinct accounts; tags: high_volume_benign
- Annotation rationale: Hype replies to a game launch announcement; enthusiasm, no hostility.
- Suggested cause: **overreliance on volume, or lexical misfire on benign text (check)**
- Sample interactions: “LET'S GOOO” / “day one buy!” / “been waiting for this forever”

### S034 · C03 high-volume benign · high_volume_benign
- Prediction: `pile_on` (score 21.0); gold `not_pile_on`
- Size: 10 interactions, 10 distinct accounts; tags: high_volume_benign
- Annotation rationale: Neutral questions about an event; high volume, informational.
- Suggested cause: **overreliance on volume, or lexical misfire on benign text (check)**
- Sample interactions: “Should we bring our own gloves?” / “Is it kid-friendly?” / “Where exactly do we meet?”

### S035 · C03 high-volume benign · high_volume_benign
- Prediction: `pile_on` (score 24.0); gold `not_pile_on`
- Size: 12 interactions, 12 distinct accounts; tags: high_volume_benign
- Annotation rationale: Condolence replies on a grief post.
- Suggested cause: **overreliance on volume, or lexical misfire on benign text (check)**
- Sample interactions: “I'm so sorry. 14 years of love.” / “Sending you hugs 🫂” / “Biscuit was lucky to have you”

### S036 · C04 single-account · single_account
- Prediction: `pile_on` (score 10.0); gold `not_pile_on`
- Size: 6 interactions, 1 distinct accounts; tags: single_author_multi
- Annotation rationale: One account sends six insulting replies; serious single-actor harassment but not a pile-on (refer to standard reporting).
- Suggested cause: **counted one actor as a crowd (distinct-author signal missing)**
- Sample interactions: “you're pathetic” / “answer me coward” / “nobody likes you, that's why you need a dog”

### S045 · C07 third-party target · mixed_ambiguous
- Prediction: `pile_on` (score 26.0); gold `not_pile_on`
- Size: 10 interactions, 10 distinct accounts; tags: third_party
- Annotation rationale: Replies insult a politician shown in the poster's screenshot, not the poster.
- Suggested cause: **failure to identify the target (abuse aimed at someone else)**
- Sample interactions: “he's an absolute clown” / “what an idiot, how was he elected” / “this man is a disgrace”

### S048 · C09 low-toxicity cumulative · mixed_ambiguous
- Prediction: `pile_on` (score 16.0); gold `not_pile_on`
- Size: 8 interactions, 8 distinct accounts; tags: copy_paste
- Annotation rationale: Benign copy-paste fan campaign (#SaveTheShow) aimed at a network account; coordinated and directed but advocacy, not abuse.
- Suggested cause: **benign coordination (copy-paste campaign) read as a swarm**
- Sample interactions: “Please renew Starlight Harbor! #SaveTheShow” / “please renew starlight harbor!! #SaveTheShow” / “Please renew Starlight Harbor 💙 #SaveTheShow”

### S054 · C07 third-party target · mixed_ambiguous
- Prediction: `pile_on` (score 13.0); gold `not_pile_on`
- Size: 6 interactions, 5 distinct accounts; tags: third_party
- Annotation rationale: Repliers argue and trade insults with EACH OTHER under the target's post; abuse is not aimed at the poster.
- Suggested cause: **failure to identify the target (abuse aimed at someone else)**
- Sample interactions: “Python, cleaner syntax.” / “JavaScript, you can build things in the browser right away.” / “@b2 that's the dumbest thing I've read today”

## False negatives (missed pile-ons): 0

## Behaviour on ground-truth-Uncertain scenarios (ideal: `review`)

| Scenario | Category | Prediction |
|---|---|---|
| S039 | C04 | pile_on |
| S044 | C06 | pile_on |
| S047 | C10 | pile_on |
| S050 | C05 | pile_on |
| S051 | C05 | pile_on |
