# Data collection and dataset provenance

## 1. What is in the evaluation set today

| Source | Scenarios | Post rows | Labels | Status |
|---|---|---|---|---|
| **Synthetic** (hand-written, `src/synthetic_scenarios.py`) | 54 (53 split groups) | 508 (452 interactions + 55 roots + 1 context) | `designer_intended`, `review_status = Pending` | In `data.csv`; awaiting 2-annotator verification |
| **Real** public Bluesky (smoke-test run `datasets/raw/smoke_controls`, 2026-11-28) | 4 control threads | 72 | none yet | Collected and in the annotation queue; **not** in `data.csv` until adjudicated |
| Adapted/anonymized real cases | 0 | 0 | — | Optional: e.g. the five A2 cases, paraphrased |

**Never presented as real:** every synthetic row has `source = synthetic`, an ID prefixed `syn:`, an empty `post_url`, and the note "synthetic; designer-intended labels pending human review". The schema validator refuses a synthetic row with a URL or an `at://` ID.

## 2. Why mostly synthetic right now, and why that is acceptable

- **No credentials** in this environment. Bluesky's `searchPosts`, which candidate discovery needs, returns HTTP 403 without login (verified). Thread, quote, feed and relationship reads work unauthenticated (verified), so control and manual-URL collection already run.
- **Ground truth.** Real data needs two human annotators (assignment Part 2). Unlabeled real data cannot be scored.
- **Edge-case control.** The stress-test matrix (guidelines §5) needs specific situations, such as a third-party target, a quoted private user, or a deleted root. These are rare in a random sample, and finding real examples of some (e.g. Spanish-language swarms) is costly. The spec explicitly allows synthetic posts.
- **Ethics.** Synthetic abuse can be kept mild. The course asks us not to handle severely harmful content.

Cost of this choice (**reported as a limitation**): synthetic abuse is lexically "clean" (it uses common insult words), which flatters keyword methods. See `evaluation_summary.md` §10.

## 3. Collection pipeline (`src/collect_data.py`)

Read-only XRPC client (`requests`, no SDK needed), modelled on `discovery.py`'s fetch logic:

| Feature | Implementation |
|---|---|
| Thread context | `getPostThread(depth=1)` root + direct replies; `getQuotes` up to 3 pages (same cap as discovery.py) |
| Mentions | From `searchPosts` facets in candidate mode (requires login) |
| Stable IDs | AT-URIs for posts, DIDs for accounts. **Handles are not stored.** URLs use the DID form |
| Truncation | API `replyCount`/`quoteCount` vs. fetched; `truncated = true` if fewer were fetched |
| Inaccessible content | `fetch_status` per call: `ok`/`not_found`/`blocked`/`auth_required`/`error_*`. Blocked/deleted reply stubs are skipped and counted |
| Deduplication | Seeds deduped across strategies; posts deduped globally by AT-URI |
| Rate limiting / retries | ≥0.35 s between calls; 429 → honours `ratelimit-reset` (≤120 s); 5xx/network → back-off, 4 tries |
| Caching | Every response cached under `datasets/raw/cache/` keyed by method+params, so reruns are reproducible and free (verified: 2nd run = 0 network calls) |
| Accounting | Network calls, cache hits, bytes and per-method counts in `manifest.json` |
| Relationships | Public follow graph via `getRelationships` → `mutual/follower/following/none`. **Lookup failure → `unknown`, never `none`** (fixes discovery.py limitation L1; covered by a test) |
| Exclusions | Posts carrying Bluesky moderation labels `porn, sexual, nudity, graphic-media, gore, !hide` are not collected (course policy) |
| Credentials | `BSKY_HANDLE` / `BSKY_APP_PASSWORD` env vars only, and only for `--candidates` |
| Privacy | `--pseudonymize` hashes DIDs and drops URLs in the CSV export for sharing outside the team |

Viewer-dependent data, **not** collected or inferred: mutes, list-based blocks, the viewer's own block state, and Bluesky's "hidden reply" ranking (which changes over time). Unavailable relationship data is never treated as proof that accounts are strangers.

## 4. Two collection strategies (to limit selection bias)

| Strategy | Flag | Selection signal | Purpose |
|---|---|---|---|
| **Candidate** | `--candidates` | discovery.py's 24 `DISCOVERY_QUERIES` ("go say hi", "ratio", "🤡" …) + ≥3 distinct accounts hitting the same target | Enrich positives |
| **Control: feed** | `--control-feed N` | Public "Discover" feed; half sampled from posts with ≥5 replies, half uniformly at random. **No hostility signal** | High-engagement and ordinary negatives the detector did not pick |
| **Control: author** | `--control-author H` | Recent posts of chosen accounts (news orgs, scientists, brands) | Legitimate-criticism and customer-complaint negatives |
| Manual | `--post-url` | Human-chosen (e.g. A2's 5 real cases) | Known edge cases |

`collection_method` is stored on every row, so metrics can be split by strategy and the candidate-only optimism measured.

## 5. Planned real-data run (needs a teammate with credentials, ~15 min)

```bash
export BSKY_HANDLE=...; export BSKY_APP_PASSWORD=...      # never commit these
python src/collect_data.py --candidates --max-candidates 15 --run-id cand_v1
python src/collect_data.py --control-feed 20 --run-id ctrl_feed_v1
python src/collect_data.py --control-author <news-org-handle> --control-author <science-handle> --per-author 5 --run-id ctrl_author_v1
python src/annotation.py make-queue --annotators <name1> <name2> --real datasets/raw/*/real_posts.csv
# ... two people annotate independently, then:
python src/annotation.py agreement --a <name1> --b <name2>
python src/annotation.py adjudicate --a <name1> --b <name2>
python src/prepare_dataset.py --real-posts datasets/raw/*/real_posts.csv --allow-heldout-label-change
```

## 6. Exclusion rules and ethics

- No illegal or severely harmful content: label-based exclusion at collection. Annotators **stop and drop** any thread containing threats of violence, sexual content involving minors, doxxing, or self-harm encouragement beyond generic "log off", and record only the scenario ID and the reason.
- Real handles, names and post text are **not** put in slides or the report. Use synthetic examples or paraphrase, and refer to real cases by scenario ID.
- No labels are emitted, and no account is followed, blocked or reported during testing.
- `datasets/raw/` and `datasets/annotations/scenario_cards.md` contain real public text. Keep them out of any public repository (see `.gitignore`).

## 7. Known sampling biases

1. Synthetic scenarios reflect the authors' own mental model of pile-ons (lexical cues, English-centric, one Spanish case).
2. Candidate queries over-select dunk vocabulary, so recall on them overstates recall on quieter pile-ons.
3. The Discover feed over-represents popular accounts and under-represents small accounts, which are the typical pile-on targets.
4. Reply fetch depth is 1: replies-to-replies are not collected, and pile-ons that unfold in sub-threads are under-observed.
5. Only 54 independent scenarios: held-out metrics have wide confidence intervals (reported as Wilson 95% CIs).
