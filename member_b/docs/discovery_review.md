# Review of `discovery.py` (A2 pile-on candidate finder, "v4: behavior + directedness")

Reviewed by Member B for reuse in data collection and evaluation. **`discovery.py` is unmodified.**
The bug fixes are in `src/discovery_patched.py`, and the exact diff is in `docs/discovery_patch.diff` (43 lines) so the owner can upstream them.

## 1. What the script does

| Stage | Functions | API calls (XRPC) | Auth needed? |
|---|---|---|---|
| Discovery | `discover_loop` searches 24 "send-people-at-someone" / dunk phrases (`DISCOVERY_QUERIES`), counts distinct authors replying to / quoting / @mentioning the same target, and queues targets with ≥`--min-hits` | `app.bsky.feed.searchPosts` | **Yes.** Returns 403 on `public.api.bsky.app` (verified 2026-11-28) |
| Thread fetch | `analyze_post` gets direct replies (v2 thread API + "hidden/other" replies), up to 3 pages of quotes | `getPostThread`, `unspecced.getPostThreadV2`, `unspecced.getPostThreadOtherV2`, `getQuotes` | No for `getPostThread`/`getQuotes` (verified 200). The v2 endpoints are *unspecced* and may change |
| Mentions | `discover_loop` collects @mention facets from search hits → `analyze_mentions` | (from search) | Yes |
| Behavior features | `score_swarm` stage 1: stranger ratio, 60-min stranger burst, spike vs. the target's median reply count, dunk ratio, copy-paste clusters, sockpuppet ratio, quote-heaviness, threadgate bypass, Bluesky-hidden replies, target-blocked count, hostility bonus | `getRelationships`, `getProfiles`, `getAuthorFeed` | No (verified 200) |
| Directedness | `Directedness`: zero-shot NLI (`MoritzLaurer/deberta-v3-base-zeroshot-v2.0`), 4 hypotheses (attack poster / critique / attack other / support) + rule post-processing `_rule`; keyword fallback if transformers is missing | none (local model) | — |
| Cross-post | `repeat_check` (same attackers on the target's other posts), `find_crews` (union-find on co-arriving attackers across ≥2 targets) | `getAuthorFeed`, `getPostThread`, `getQuotes` | No |
| Output | `save` → `harassment_candidates.json` + `examples.md` (always written to the CWD) with verdicts `LIKELY_COORDINATED` / `NEEDS_REVIEW` / `NOT_COORDINATED` | — | — |

Authentication: `Client().login(os.environ["BSKY_HANDLE"], os.environ["BSKY_APP_PASSWORD"])`. It raises a bare `KeyError` if the variables are unset, and no unauthenticated mode exists even though most read endpoints are public.

## 2. Reusable for data collection (neutral plumbing)

| Component | Reuse in Member B code | Notes |
|---|---|---|
| `call()` retry/back-off wrapper | Same pattern re-implemented in `src/collect_data.py` (`XrpcClient`), adding disk caching and an API-call counter | Original returns `None` on *any* final error, so callers cannot tell "not found" from "rate-limited out". The collector records this as `fetch_status` |
| `analyze_post` fetch half (replies + hidden replies + quotes) | Same endpoints and the same `depth == 1` direct-reply filter | Scoring logic stripped out |
| `item()` record shape, `embedded_uri()`, `url_to_uri()`, `post_context()` | Logic mirrored on raw JSON (the collector uses plain XRPC JSON, not SDK models, so it can run without `atproto`) | `post_context` gives the `parent_text` / quoted-post context field |
| Mention-facet parsing in `discover_loop` | Used for `interaction_type = mention` | |
| `DISCOVERY_QUERIES` | Used **only** by the *candidate* strategy, and kept separate from the control strategy (see `data_collection.md`) | They select on dunk vocabulary, so a dataset built only from them is biased toward the signals the detector uses |
| `get_profiles`, `relationships` | Optional enrichment (`--enrich`). Results are stored as nullable fields | See limitation L3 |

## 3. Prediction logic (not reused as ground truth)

`Hostility`, `Directedness`, `is_dunk`, `copy_clusters`, `max_in_window`, `score_swarm`, `verdict`, `repeat_check` and `find_crews` are **detector logic**. Member A will likely build on them. Member B therefore:
- never uses their output to assign ground truth, and
- does not select the held-out set with them.
They are wrapped **only** as an optional *reference predictor* (`evaluation/discovery_reference.py`), which shows how the A2 prototype scores on the evaluation set before Member A's labeler arrives.

## 4. Bugs found (reproduced, not just suspected)

| ID | Location | Bug | Reproduction | Fixed in patched copy? |
|---|---|---|---|---|
| B1 | `score_swarm`, lines 501–508 | `main` is assigned only in the `else` (not-directed) branch, but read in the `context_limited` branch, which runs only for `pile_on`/`mass_pile_on`/`backlash_review`. **Any pile-on on an image/link post with <40 chars of text raises `UnboundLocalError`**, and `call()` does not wrap it, so `--discover` crashes. The "gate: only X% attack the poster" message was also mis-indented, so `not_directed` results never explained themselves | `score_swarm(..., context={"text":"lol","has_embed":True,...})` → `UnboundLocalError: cannot access local variable 'main'` | ✅ moved the message into the `else` branch |
| B2 | `parse_time` | `createdAt` without an offset gives a naive datetime. Comparing it with aware datetimes (`max_in_window`, `is_sockpuppet` vs `datetime.now(timezone.utc)`) raises `TypeError` | mixed timestamps → `TypeError: can't compare offset-naive and offset-aware datetimes` | ✅ treat naive as UTC |
| B3 | `analyze_post` | `client.app.bsky.unspecced.get_post_thread_v2` is resolved *before* `call()`, so an SDK without that method raises `AttributeError` outside the retry wrapper | Present in atproto 0.0.75 installed here; older SDKs would crash | ⬜ documented only |
| B4 | `main()` | `os.environ[...]` gives a bare `KeyError` when credentials are missing | — | ⬜ documented; the collector checks and explains |
| B5 | Docstring | Says `find_coordinated_harassment.py`; the file is `discovery.py` | — | ⬜ cosmetic |
| B6 | `save()` | `examples.md` is always written to the CWD and overwrites silently; real handles are written to it | — | ⬜ documented (privacy note) |
| B7 | `repeat_check`, `save` messages | Hard-code "her" for the target | — | ⬜ wording; recommend "the target" |

## 5. Methodological limitations relevant to evaluation

- **L1: Missing data counts as evidence.** If `getRelationships` fails or returns nothing, `rel.get(did, {})` is empty, so **every interactor counts as a "stranger"** (reproduced: 8/8 strangers when the lookup returns nothing). Unavailable relationship data then inflates `stranger_ratio`. The evaluation schema keeps `relationship_known` separate so that unknown is never read as "stranger".
- **L2: Sockpuppet heuristic.** `<15 followers or <30 days old` treats new or small accounts as suspicious. Our guidelines forbid using this as ground-truth evidence (newcomers, marginalized users and alt accounts are disproportionately affected).
- **L3: Viewer dependence.** Relationships are *public graph* data on AT Protocol, but blocks via lists, mutes and deleted posts are not fully visible. `hidden` replies depend on Bluesky's own ranking at fetch time and are not stable.
- **L4: Fetch caps vs. API totals.** Replies are capped by the thread API, quotes at 300, and NLI at a 60-item sample. `est_attackers` extrapolates from samples. The collector records `truncated = true` when `reply_count` from the API exceeds what was fetched.
- **L5: Thresholds are untuned constants** (`MIN_STRANGERS=5`, burst ≥8, `DIRECTED_GATE=0.25`, etc.) chosen during A2 exploration. Nothing shows they were tuned on held-out data, which is why baselines and the reference predictor are tuned on the **development split only**.
- **L6: Scale of NLI.** Up to 60 × 4 hypotheses = 240 NLI forward passes per candidate post (DeBERTa-base). On CPU this is the dominant cost, so the benchmark separates model-init time from inference time.
- **L7: Selection bias.** Search phrases (`"ratio"`, `"this you"`, `"🤡"`) are the same surface cues `is_dunk` scores. A test set found only this way would overstate recall and understate false positives on ordinary disagreement. Control collection is mandatory.
- **L8: Public-figure penalty** (`-1` at 50k followers) is a policy choice, not a measured effect. Evaluation reports results by target type where metadata exists.

## 6. Dependencies

`atproto` (required at import), optional `transformers` + `torch` (NLI), optional `detoxify`. With the venv here (Python 3.12, atproto 0.0.75), `import discovery` succeeds. Without torch/transformers, `Directedness` prints a warning and falls back to keyword rules.
