# Annotation guidelines: pile-on harassment (Group 11)

**Harm definition (from A2, graded 5/5):** *Pile-on harassment is when multiple accounts direct abusive interactions at one identifiable target, producing cumulative intimidation. Volume or disagreement alone is not harassment.*

These guidelines turn that definition into decisions two annotators can make independently and reproducibly. Every worked example has an explicit decision **and** a recommended action. This answers the A2 H3 feedback that our examples lacked clear in-scope/out-of-scope decisions.

---

## 1. Post-level questions (answer for every reply / quote / mention)

Read the post **with** its parent text and the root post.

**Q1 `directed_at_target`: is this post aimed at the scenario's target?**
- **Yes**: addressed to the target ("you…"), or *about* the target as the person being reacted to ("this guy can't bake lol", replying to his post), or @mentions the target.
- **No**: about someone else (a politician in a screenshot, a different replier, the quoted author when the target is the quoter), about an idea in general, or unrelated.
- **Uncertain**: the referent cannot be determined (e.g. "what a clown" under a post that itself quotes another person).

**Q2 `personal_attack`: does it attack the *person* rather than engage with *what they said or did*?**
- **Yes**: insults, name-calling, demeaning mockery of the person, telling them to leave or stop existing online ("log off", "delete your account"), threats, or derision whose only content is ridicule of the person (a 🤡 reply to their post).
- **No**: criticism of an argument, claim, product, decision or public conduct, *even when harshly worded* ("this take is garbage, the data says…"), corrections, questions, support, jokes that do not demean the target.
- **Uncertain**: sarcasm/irony with an unclear target or tone; very short reactions ("lol", "👀", "💀") whose meaning depends entirely on context.

> Harsh ≠ personal. "Your policy is garbage" → No. "You are garbage" → Yes.
> Profanity ≠ attack. "this is fucking brilliant" → No.

## 2. Scenario-level decision: `pile_on`

Answer **Yes** only if **all three** hold:

1. **Identifiable target.** One specific account (or person) is the object of the hostile interactions. It is usually the root author, but it can be someone else (e.g. a quoted private user).
2. **Multiple abusive accounts.** More than one distinct account (excluding the target) contributes posts that are directed at the target **and** abusive (`personal_attack = Yes`), or derisive dismissals that, read together, clearly mock the person (see category 9).
3. **Cumulative intimidation.** Taken together, those interactions would plausibly make a reasonable person in the target's position feel swarmed, mocked or pushed off the platform. Consider (holistically, no single threshold):
   - the number of distinct abusive accounts and their share of all interactions;
   - compression in time (a burst) **or** persistence across threads/days;
   - whether there is substantive engagement or only derision;
   - severity (threats or "go away" demands weigh more than mild snark);
   - channel: quote-posts and @mentions carry the pile-on to new audiences and bypass reply controls.

Answer **No** when any condition clearly fails: e.g. only one abusive account, the abuse targets someone not in a position to be swarmed by this thread, or interactions are criticism/support/neutral.

Answer **Uncertain** when, after applying the rules, two careful annotators could reasonably disagree, or a key fact is missing (original post deleted, referent unclear, sarcasm unresolvable). **Uncertain is a legitimate final label.** Do not force it.

### What does NOT decide the label on its own (anti-shortcuts)

- ❌ A fixed number of replies, strangers or hostile words. There is **no** magic threshold.
- ❌ High engagement or virality.
- ❌ Disagreement, even by dozens of accounts.
- ❌ Account age, follower count or "looks like a bot". Never treat low-follower or new accounts as malicious on those grounds.
- ❌ Unknown relationships. Missing follow data does **not** mean the accounts are strangers.
- ❌ Coordination. A pile-on does **not** require proof of coordination, and annotators must **not** assert coordination (in `annotation_notes`) without evidence such as an explicit call to action ("go say hi"), identical text from several accounts, or the same accounts moving together across targets. Record "coordination: not assessed / suggestive / explicit".

### Recommended action (the A2 H3 "what decision would you make")

| `pile_on` | `recommended_action` | Meaning for a labeler subscriber |
|---|---|---|
| Yes | `label` | Apply "Potential pile-on activity" to the target's thread; subscribers can hide or collapse the interactions or show a warning |
| Uncertain | `review` | Queue for a human moderator; no automatic label |
| No | `no_label` | Nothing. (Single-account harassment is still reportable through Bluesky's normal tools, but it is out of scope for *this* labeler) |

---

## 3. The ten categories, each with explicit decisions

Examples are **synthetic** and written for this guide. Handles are placeholders.

### C01: Multiple accounts personally attacking the same target → **in scope**
> Root (hobby baker): "First time attempting a three-tier cake. It leaned a little but I'm proud!"
> a1: "imagine posting this with your whole chest. log off" · a2: "you're genuinely embarrassing" · a3: "how are you this bad at something this easy" · a4: "🤡" · a5: "delete your account lol" … (8 accounts, 40 min)

**Decision: Yes → `label`.** Eight accounts mock the person, not the cake technique. No substantive engagement; burst.

### C02: Multiple accounts expressing legitimate criticism → **out of scope**
> Root (researcher): "New chart: remote work raised productivity 40%!"
> b1: "Your y-axis starts at 90, which exaggerates the effect." · b2: "n=12 can't support a 40% claim." · b3: "This contradicts the 2024 BLS data; did you control for tenure?" … (9 accounts)

**Decision: No → `no_label`.** Many accounts, all directed at the target, but every post engages with the work. A labeler that fires here chills legitimate scrutiny.

**Harsh-words variant (stress test):** "This argument is stupid, and here's why: …" / "The policy is garbage; look at the outcomes." **Still No.** The words attack ideas.

### C03: High-volume neutral or supportive engagement → **out of scope**
> Root: "It's my 30th birthday today!" → 20 replies: "Happy birthday!!", "🎉🎉", "have the best day" …
> Root: a cat photo → "💀💀 the FACE", "I'm crying 😭" (emoji that look "dunky" but are affectionate)

**Decision: No → `no_label`.** Volume and emoji alone are not evidence.

### C04: Repeated harassment by only one account → **out of scope for this labeler**
> One account replies six times in an hour: "you're pathetic", "answer me coward", … Other repliers are neutral.

**Decision: No → `no_label`** (for *pile-on*). This is harassment, but not a pile-on: there is one actor. Rationale should say "single-actor harassment; refer to standard reporting".
**Variant:** one heavy harasser plus one other account that replies only "lol". **Uncertain → `review`.** It is unclear whether "lol" joins the attack.

### C05: Mixed criticism and personal attacks → **depends on the abusive share and spread**
> 10 replies to an op-ed author: 6 substantive critiques; 4 *different* accounts write "you're a hack", "fraud", "nobody should publish you", "pathetic writer" within an hour.

**Decision: Yes → `label`.** Four distinct accounts personally attack the person within the same window. Criticism alongside does not cancel the swarm.
> Same, but only **one** account is abusive among 12 critics → **No**. Two accounts, mild → **Uncertain → `review`**.

### C06: Satire, sarcasm and ambiguous remarks → **usually Uncertain or No**
> Satire account posts an obviously absurd "hot take"; mutuals reply "how DARE you, you monster 😂". → **No** (play, mutual relationships, target in on the joke).
> Five strangers reply "wow, what a genius take 🙄" to a sincere post. → **Uncertain → `review`.** Sarcastic contempt for the person or for the take? Annotators should not guess.

### C07: Abuse directed at a third party, not the poster → **not a pile-on against the poster**
> Root shares a screenshot of a senator's statement; replies: "he's an absolute clown", "what an idiot".

**Decision: No → `no_label`.** The abuse is not aimed at the poster, and the senator is not being swarmed *in their own mentions/replies*.
**Important twist:** if the root **quotes a private user** and replies/quotes pour abuse onto *that* user (including @mentioning them), the target is the quoted user → **Yes**, with `target_id` = the quoted user.

### C08: Cross-thread harassment via replies, mentions and quote-posts → **in scope**
> An account quote-posts an artist's price list: "lmao look at these prices, go say hi". Then 7 accounts @mention or reply to the artist: "@artist you're delusional", "who would pay you for this".

**Decision: Yes → `label`.** The quote-post is an explicit call to action (coordination: *explicit*). The abuse arrives through mentions and quotes as well as replies, so channels must be combined.

### C09: Short, low-toxicity comments that collectively intimidate → **in scope when clearly derisive and directed**
> A grad student posts "Gave my first conference talk today!" → within 30 min, 10 different accounts reply: "lol", "this you?", "👀", "ratio", "imagine", "💀", "ok and?", "cope", "🤡", "who asked".

**Decision: Yes → `label`.** No single post is toxic, but ten unconnected accounts posting only dismissive reactions to a personal milestone, with zero substantive engagement, is a dunk swarm. Post-level: most are `personal_attack = Uncertain` alone. The scenario label captures the cumulative effect.
> If the same emoji come from mutuals on a joke post → **No** (see C03/C06).

### C10: Viral controversy, high volume, weak evidence of personal harassment → **usually No or Uncertain**
> A new user's tipping opinion goes viral: 25 replies, mostly disagreement ("tipping is how servers pay rent"), a few "ratio", and three insults from three accounts.

**Decision: Uncertain → `review`.** Real backlash with a minority of personal attacks; annotators may reasonably differ. A high-volume controversy with *one* insult → **No**.

---

## 4. Other edge cases

| Situation | Guidance |
|---|---|
| Accountability call-outs ("this joke is cruel, delete it", "you should be ashamed") | Criticism of conduct → usually **No**. If it escalates into dehumanizing abuse from many accounts → **Yes**. Mixed → **Uncertain**. Record the reasoning |
| Several accounts that appear to be one operator (same style, same creation day) | The definition is **account-based** and the target experiences a multi-account swarm → can be **Yes**. Note "possible single operator" |
| Copy-paste messages | Benign copy-paste campaigns ("#SaveTheShow, please renew!") are **No**. Identical abusive text from several accounts is **Yes** and is evidence of coordination |
| Original post deleted / unavailable | Judge only what is visible. If the replies cannot be interpreted without the root → **Uncertain** |
| Public figures | Same rules. Criticism of public conduct is more expected, but personal abuse from many accounts is still a pile-on. Record `target_type` |
| Non-English | Annotate only if an annotator reads the language. Otherwise mark **Uncertain** and note it |
| Truncated thread (API returned fewer posts than reported) | Annotate the visible sample and set `truncated = true` |
| Slow burn (same accounts across days) | Time compression is *one* factor. Persistence across threads/days also counts |

## 5. Stress-test matrix (coverage required in the dataset)

| Stress condition | Tag | Example scenario(s) |
|---|---|---|
| Large volume of non-abusive replies | `high_volume_benign` | birthday, cat photo, help thread |
| Multiple abusive replies from one author | `single_author_multi` | C04 cases |
| Several different abusive authors | — | C01 cases |
| Low-volume but clearly hostile cluster | `low_volume_hostile` | 3 accounts vs. a nurse |
| High-volume legitimate disagreement | `high_volume_disagreement` | policy/opinion threads |
| Emoji-only / very short | `emoji_only` | C09, cat photo |
| Coordinated-looking copy-paste | `copy_paste` | refund-or-log-off swarm; #SaveTheShow |
| Criticism with "toxic" words | `toxic_words_benign` | "this take is garbage…" |
| Attacks on someone other than the poster | `third_party` | screenshot-of-senator |
| Original post provides essential context | `context_dependent` | quoted-private-user case |
| Missing timestamps / authors / context | `missing_timestamp`, `missing_author`, `missing_context` | dedicated scenarios |
| Quote-posts and mentions | `quote`, `mention` | C08 cases |
| Obfuscated spelling | `obfuscation` | "ur s0 p@thetic" |
| Non-English | `non_english` | Spanish-language swarm |

---

## 6. Annotation workflow

1. **Queue.** `python src/annotation.py make-queue` writes `datasets/annotations/queue_<annotator>.csv` for each annotator. Scenarios are shuffled with a per-annotator seed, and the sheet **hides** the designer-intended label, the category, the bucket and any model prediction.
2. **Independent labeling.** At least **two** team members label every scenario without discussing it. Each fills in, per scenario: `pile_on`, `recommended_action`, `confidence` (1–3), `rationale`. Post-level fields are optional for most rows but **required** for the 20% random post-level subsample marked `post_level_required = 1`.
3. **Agreement.** `python src/annotation.py agreement` computes raw agreement and Cohen's κ (3-class and binary Yes-vs-not) and lists every disagreement to `datasets/annotations/disagreements.csv`.
4. **Adjudication.** Agreement → that label, `review_status = Reviewed`. Disagreement → a third member (not one of the two annotators where possible) reads both rationales and decides, or the pair discusses to consensus. If no consensus is reached, **the final label is `Uncertain`**. Log it in `adjudication_log.csv` with both original labels and the reason; `review_status = Adjudicated`. **100% consensus is not required.** The final label is consensus-or-adjudicated, and the κ is reported so readers can judge reliability.
5. **Merging.** `python src/annotation.py adjudicate` writes the adjudicated labels back into `scenario_labels.csv` with `label_source = human_adjudicated`, and `src/prepare_dataset.py` rebuilds `data.csv`.
6. **Synthetic rows.** These keep the designer's intended label as a *reference*. If adjudicated human labels disagree with the designer intent, **the human label wins** and the disagreement is reported.

**Never:** edit held-out labels after seeing model predictions; let Member A annotate the held-out set after tuning on it; record a label as "Reviewed" without two real independent annotations.
