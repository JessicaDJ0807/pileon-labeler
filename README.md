# Pile-on harassment labeler

CS 5342 Assignment 3, **Group 11**

Members: 
Jia Bo    jb2848
Po-Chun Chen    pc763
Jessica Hsiao    dh779
Dylan Johnson Restrepo    ddj33

## What it labels

| Label | Applied to | Meaning |
|---|---|---|
| `potential-pile-on` | the post being swarmed | A sudden wave of replies/quotes from accounts outside the author's network, a meaningful share of which personally attack or mock the author. Informational badge; it also nudges would-be repliers. Never used to hide the victim's post. |
| `pile-on-reply` | a stranger's reply or quote | Personally attacks or mocks the author of a labeled pile-on. Criticism, support and talk about third parties are never labeled. |
| none + review queue | mixed backlash, image-only posts | Routed to `results/review_queue.jsonl` for a human instead of a public label (A2: labels only after review). |

Accounts are never labeled and no list of attackers is published (A2 risk: labels as a target list).

## Pipeline

```
URL ──> precheck: replies+quotes >= 10? (1 API call) ──no──> []
          │
          v
stage 1  behaviour (API metadata only): stranger ratio, 60-min stranger burst, volume vs. the
         author's normal replies, dunk ratio, copy-paste clusters, sockpuppets, quote-heavy,
         Bluesky-hidden replies, threadgate bypass, accounts the author blocked  ──score < 3──> []
          │
          v
stage 2  directedness (local zero-shot NLI, DeBERTa-v3): for <= 60 sampled strangers, does the
         reply attack the POSTER, mock them ("lol"), criticise the post, target a third party,
         or support?  Hidden replies over-sampled and re-weighted.
          │
          v
stage 3  repeat check (borderline cases only): do the same attackers come back on the
         author's other posts?
          │
          v
policy   pileon/policy.decide()  (pure function, thresholds in pileon/config.py)
```

Decision rules (A2 policy as code):

| Category | Rule | Labels |
|---|---|---|
| `pile_on` | abuse share >= 20% (50% for public figures) and ~10+ attackers | `potential-pile-on` |
| `mass_pile_on` | not a public figure, ~30+ attackers, criticism < 35%, third-party talk <= 35% | `potential-pile-on` |
| `sustained_pile_on` | borderline, and 3+ attackers return on 2+ other posts | `potential-pile-on` |
| `backlash_review` | abuse share 15% to the label threshold | none, review |
| `context_limited_review` | image/link post without text or alt text | none, review |
| `not_directed` / `supportive_swarm` / `no_swarm` / `low_activity` | viral, third-party target, support, friends, few replies | none |

A single reply gets `pile-on-reply` only when its parent is labeled, the author is a stranger, and
the attack is confident: an insult / person-aimed profanity / dunk pattern, or an NLI attack score
>= 0.85. A mid score alone still counts toward the post-level share but does not label one reply
(heated or sarcastic disagreement scores there too). Hostile text ("shut the fuck up", "dumbshit")
overrides the model's `critique`, and Bluesky-hidden replies containing an insult count as attacks.

"Abuse share" = share of strangers labeled `poster`, plus `mockery` only when at least 10%
also attack directly (otherwise a funny viral post full of "lmao" would be flagged).
Public figure = verified, 50k+ followers, a bio naming a public office, or
`labeler-inputs/pile-on/public-figures.csv`.

## Results (data.csv, replay mode)

| | potential-pile-on (4 posts) | pile-on-reply (16 replies) | all labels |
|---|---|---|---|
| **Main: local NLI + rules (default)** | P 1.00 / R 1.00 | P 1.00 / R 0.625 (10/16) | P 1.00 / R 0.70 / FPR 0% |
| Opt-in: Claude (`--stage2 llm`) | P 1.00 / R 1.00 | P 1.00 / R 0.875 (14/16) | P 1.00 / R 0.90 / FPR 0% |

Source: `results/metrics.json` (main) and `results/llm/metrics_llm.json` (Claude).

The default stays the local model: Claude needs an Anthropic API key (unless its answers are already in
`fixtures/llm/`) and sends post and reply text to Anthropic's API.

## Files

**Labeler**

| File | Description |
|---|---|
| `policy_proposal_labeler.py` | The labeler. `PolicyProposalLabeler(client, input_dir).moderate_post(url) -> List[str]` (starter-code interface); `explain(url)` returns the full decision trace. Can also be run on one URL from the command line. |
| `pileon/__init__.py` | Makes `pileon/` a package. |
| `pileon/config.py` | Labels, decision categories and all thresholds. |
| `pileon/bsky_api.py` | All Bluesky API calls; turns responses into plain dicts; record/replay fixture cache; counts API calls and bytes. |
| `pileon/signals.py` | Stage 1 behaviour signals, public-figure and image-only detection. |
| `pileon/directedness.py` | Stage 2 zero-shot NLI classifier with a keyword fallback. |
| `pileon/llm_directedness.py` | Optional stage 2 with Claude (`--stage2 llm`): batched JSON-schema labeling, disk cache, keyword fallback on refusal. |
| `pileon/policy.py` | Stage 2/3 evidence and the `decide()` policy. |
| `pileon/text_rules.py` | Dunk / insult / critique regexes, timestamp parsing, handle redaction. |
| `pileon/session.py` | Login from `.env` and label emission (same Ozone call as the starter `label.py`). |
| `labeler-inputs/pile-on/public-figures.csv` | Handles treated as public figures / officials (stricter threshold). |
| `labeler-inputs/pile-on/label-definitions.json` | Definitions of our two labels, used to declare them in Ozone. |

**Evaluation and demo**

| File | Description |
|---|---|
| `test_policy_labeler.py` | Evaluation script: accuracy, precision, recall, F1 and false-positive rate per label and case type; latency, API calls, KB and memory; `--sweep` for thresholds; `--emit_labels` to emit to Bluesky. |
| `data.csv` | Our labeled test set: `URL,Labels,case_type,notes` (Labels is a JSON list). |
| `ANNOTATION.md` | How `data.csv` was collected and labeled (rubric and agreement rule). |
| `demo.py` | Prints a readable explanation of the decision for each URL, with handles redacted. |
| `fixtures/` | Recorded API responses, so all results can be reproduced offline with `--mode replay`. |
| `results/` | Output of the evaluation on `data.csv` in replay mode: `predictions.csv`, `metrics.json`, `sweep.csv`. |
| `results/live_cost/` | Same evaluation run against the live API, used for the cost numbers (latency, API calls, KB). |

**Tests**

| File | Description |
|---|---|
| `tests/test_labeler.py` | Offline pytest tests of the policy, signals and metrics on synthetic threads. |
| `tests/test_live_path.py` | Tests the live code path with a mock atproto client and a fake NLI model. |
| `tests/test_llm_stage2.py` | Tests the Claude stage 2 with a fake client (batching, cache, refusal fallback). |
| `tests/synthetic.py` | Builds 12 synthetic threads (no real accounts) and writes them as fixtures. |
| `tests/build_synthetic_fixtures.py` | Writes the synthetic threads to `tests/fixtures_synthetic/` and `tests/synthetic_data.csv`. |
| `tests/synthetic_data.csv`, `tests/fixtures_synthetic/` | The generated synthetic test set (19 labeled rows) and its fixtures. |

**Data collection**

| File | Description |
|---|---|
| `find_coordinated_harassment.py` | Our earlier discovery script, used to search Bluesky for candidate pile-on threads. |
| `harassment_candidates.json`, `examples.md` | Candidates found by the discovery script (JSON and a readable summary). |
| `targets.txt`, `targets2.txt` | Target post URLs picked from the candidates for annotation. |
| `tools/make_annotation_sheet.py` | Builds a blind annotation sheet (each target post plus a sample of its replies). |
| `annotation_sheet.csv`, `annotation_sheet2.csv` | Annotation sheets made from `targets.txt` and `targets2.txt`; finished rows went into `data.csv`. |

**Setup**

| File | Description |
|---|---|
| `README.md` | This file. |
| `requirements.txt` | Python dependencies. |
| `.env.example` | Template for the Bluesky credentials (copy to `.env`). |

## How to run

The real Bluesky data is not in this public repository (it contains handles and reply text): `data.csv`,
`fixtures/`, `results/**/predictions.csv`, `harassment_candidates.json`, `examples.md`, `targets*.txt` and the
annotation sheets are shared within the group separately. Copy them into the repository root at the same
paths; `.gitignore` keeps them out of commits. The synthetic tests in step 1 need none of them.

```bash
pip install -r requirements.txt          # torch/transformers optional (see --no-nli)
cp .env.example .env                     # fill in the labeler account + app password

# 1. offline checks (no login, no model download)
pytest -q tests/
python tests/build_synthetic_fixtures.py
python test_policy_labeler.py tests/synthetic_data.csv --mode replay \
    --cache-dir tests/fixtures_synthetic --no-nli --out results/synthetic

# 2. real data: first run records fixtures/ (live API), later runs replay them
python test_policy_labeler.py data.csv                    # records + evaluates
python test_policy_labeler.py data.csv --mode replay --sweep
python test_policy_labeler.py data.csv --mode replay --emit_labels   # stress test: emit labels

# 2b. stage 2 with Claude instead of the NLI model (needs ANTHROPIC_API_KEY in .env or the
#     environment; answers are cached in fixtures/llm/<model>.json, so reruns are free)
python test_policy_labeler.py data.csv --mode replay --stage2 llm --out results/llm

# 3. one post / demo
python policy_proposal_labeler.py <url> --mode replay
python demo.py <url1> <url2> <url3> --mode replay
```

Ship `fixtures/` with the submission so graders can reproduce the results with
`--mode replay` (no login and identical numbers even if posts are deleted).
Cost numbers (latency, API calls, KB) for the report must come from a live/auto run;
in replay mode API calls are 0 by design. The first NLI run downloads ~700 MB.
