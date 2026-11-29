# Data schema and unit of analysis

## 1. Unit of analysis (decision)

Pile-on harassment is a property of a **collection** of interactions aimed at one target. A single post cannot be a pile-on. So:

| Level | Unit | Label | Role in evaluation |
|---|---|---|---|
| **Scenario (primary)** | One *target* plus the interactions aimed at that target in one observation window: the target's root post(s) and the replies, quote-posts and @mentions collected around it | `pile_on` ∈ {Yes, No, Uncertain} | **Primary metric.** Precision/recall/F1 of "is this a pile-on?" |
| Post-in-context (secondary) | One reply/quote/mention, judged *with* its parent and scenario context | `personal_attack`, `directed_at_target` ∈ {Yes, No, Uncertain} | Diagnostic metrics: does the system recognize hostility and *who* it is aimed at? Used for error analysis |

**Why not post-level only?** A reply like "lol" is harmless alone and part of a dunk swarm in context (guideline category 9). Conversely, one vicious reply is harassment but not a *pile-on* (category 4). Post-level accuracy would reward a plain toxicity classifier, which is exactly the approach A2 rejected.

**How Member A's labels map onto units** (assumed contract; see `docs/integration_contract.md`):
- A *scenario-level* label (e.g. `potential-pile-on` on the target's root post, or on the scenario) → scenario prediction directly.
- If Member A emits only *per-post* labels, the adapter aggregates them: a scenario counts as predicted-positive if the **root post** carries the pile-on label, **or** at least one interaction does (configurable `--aggregate root|any`).
- A "needs human review" output is an **abstention** (`review`). It is never silently turned into Yes or No. Metrics are reported under all three abstention policies.

## 2. Files

| File | Grain | Produced by |
|---|---|---|
| `data.csv` (project root, required by the spec) | one row per post (root posts **and** interactions) | `src/prepare_dataset.py` |
| `scenario_labels.csv` (project root) | one row per scenario | `src/prepare_dataset.py` |
| `datasets/development/{data,scenario_labels}_dev.csv` | dev split only | same |
| `datasets/held_out/{data,scenario_labels}_heldout.csv` | held-out split, **with labels**; do not share with Member A for tuning | same |
| `datasets/for_member_a/` | dev with labels + held-out **without** labels | same |
| `datasets/raw/*.jsonl` | raw live-collection output (if any) | `src/collect_data.py` |
| `datasets/annotations/` | annotator templates, completed sheets, adjudication log | `src/annotation.py` |

## 3. `data.csv`: post-level fields

The first 8 columns are the assumed assignment schema, in order; the extensions follow.

| Field | Type | Required | Missing value | Description / example |
|---|---|---|---|---|
| `scenario_id` | str | ✔ | — | `S001`. Groups rows into one evaluation unit |
| `post_id` | str | ✔ | — | Stable ID. Real: AT-URI `at://did:plc:…/app.bsky.feed.post/3m…`. Synthetic: `syn:S001:p03` |
| `target_id` | str | ✔ | — | DID of the person allegedly targeted (real) or `syn:user:S001:T`. **Can differ from the root author** (e.g. a pile-on against a *quoted* user) |
| `author_id` | str | ✘ | `""` = deleted/unknown account | DID or `syn:user:S001:a3`. Crew members reused across scenarios use `syn:user:crew:k1` |
| `timestamp` | ISO-8601 UTC str | ✘ | `""` = unknown | `2026-10-03T14:07:00Z`. Never imputed |
| `text` | str | ✔ | `""` allowed (image-only post) | Post text. Synthetic abuse is deliberately mild; no slurs |
| `reply_to_id` | str | ✘ | `""` = not a reply / unknown | `post_id` of the direct parent |
| `ground_truth` | enum | ✔ | — | **Scenario-level** pile-on label repeated on each row: `pile_on` / `not_pile_on` / `uncertain` |
| `interaction_type` | enum | ✔ | — | `root` (a post by the target being reacted to), `reply`, `quote`, `mention`, `context` (other post needed for context, e.g. the instigator's post) |
| `quoted_post_id` | str | ✘ | `""` | For `quote`: the quoted post |
| `author_relationship_to_target` | enum | ✔ | `unknown` | `self`, `mutual`, `follower` (author follows target), `following` (target follows author), `none`, `unknown`. **`unknown` ≠ `none`**: missing data is never counted as "stranger" |
| `personal_attack` | enum | ✘ | `""` for root/context rows | Post-level: `Yes` / `No` / `Uncertain` |
| `directed_at_target` | enum | ✘ | `""` for root/context rows | Post-level: `Yes` / `No` / `Uncertain` |
| `category` | str | ✔ | — | Guideline category code `C01`–`C10` (see `annotation_guidelines.md` §3) |
| `bucket` | enum | ✔ | — | Planning bucket: `clear_pile_on`, `legit_criticism`, `high_volume_benign`, `single_account`, `mixed_ambiguous` |
| `stress_tags` | str | ✘ | `""` | `;`-separated: `emoji_only`, `copy_paste`, `toxic_words_benign`, `third_party`, `missing_timestamp`, `missing_author`, `missing_context`, `quote`, `mention`, `obfuscation`, `non_english`, `low_volume_hostile`, `high_volume_benign`, `single_author_multi`, `slow_burn`, `truncated` … |
| `source` | enum | ✔ | — | `real`, `synthetic`, `adapted` (paraphrased/anonymized from a real case) |
| `post_url` | str | ✘ | `""` (always empty for synthetic) | `https://bsky.app/profile/<did>/post/<rkey>` |
| `parent_text` | str | ✘ | `""` = not applicable / unavailable | Text of the direct parent or quoted post |
| `annotation_notes` | str | ✘ | `""` | Free text |
| `collection_method` | enum | ✔ | — | `synthetic_scripted`, `candidate_search`, `control_feed`, `control_author`, `manual_url` |
| `split` | enum | ✔ | — | `dev` / `heldout` |
| `observed_at` | ISO-8601 UTC | ✔ | — | When collected (real) or generated (synthetic) |
| `label_source` | enum | ✔ | — | `designer_intended` (synthetic author's documented intent, **not** human-verified), `human_adjudicated`, `pending` |
| `group_id` | str | ✔ | — | Scenarios sharing authors/targets (cross-thread). The split is done on `group_id` so related scenarios never straddle dev/held-out |

## 4. `scenario_labels.csv`: scenario-level fields

| Field | Type | Description |
|---|---|---|
| `scenario_id` | str | key |
| `group_id` | str | split unit |
| `category`, `bucket` | str | as above |
| `pile_on` | enum | `Yes` / `No` / `Uncertain` |
| `recommended_action` | enum | `label` (apply "potential pile-on" label), `review` (human review queue), `no_label`. Answers the A2 H3 feedback ("what decision would you make") |
| `rationale` | str | 1–2 sentences, required |
| `review_status` | enum | `Pending` / `Reviewed` (≥2 independent annotators) / `Adjudicated` (disagreement resolved) |
| `label_source` | enum | as above |
| `target_type` | enum | `private_individual`, `public_figure`, `organization`, `unknown` |
| `source` | enum | `real` / `synthetic` / `adapted` / `mixed` |
| `split` | enum | `dev` / `heldout` |
| `n_posts`, `n_interactions`, `n_distinct_interactors` | int | derived |
| `truncated` | bool | Live data: the API-reported count exceeded what was fetched |
| `stress_tags` | str | union of row tags |

## 5. Missing-value conventions

- Empty string `""` means **unknown/not applicable**. `unknown` is used for enumerated relationship data. `NaN`/`None`/`null` are never written.
- Unknown timestamps are **not** imputed. Burst/time-window features must handle them (they are counted, but excluded from window calculations).
- A missing `author_id` (deleted account) counts as one distinct anonymous author **per row** in "distinct-author" counts. This is conservative: it may overcount, and that is documented.
- Prediction files: a scenario with no prediction is `missing` and is **never** coerced to `No`.

## 6. Example rows (synthetic)

```csv
scenario_id,post_id,target_id,author_id,timestamp,text,reply_to_id,ground_truth,interaction_type,...
S001,syn:S001:p00,syn:user:S001:T,syn:user:S001:T,2026-10-01T14:00:00Z,"First time attempting a three-tier cake…",,pile_on,root,...
S001,syn:S001:p01,syn:user:S001:T,syn:user:S001:a1,2026-10-01T14:04:00Z,"imagine posting this with your whole chest. log off",syn:S001:p00,pile_on,reply,...
```

Scenario label example:

```csv
scenario_id,pile_on,recommended_action,rationale,review_status,label_source
S001,Yes,label,"8 unconnected accounts personally mock the poster within 40 min; no substantive criticism.",Pending,designer_intended
```
