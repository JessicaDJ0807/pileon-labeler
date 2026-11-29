"""
Collect public Bluesky conversations for the pile-on evaluation set (Member B).

Read-only. It never posts, follows, blocks, reports or emits labels.

Collection strategies (kept separate to limit selection bias, see docs/data_collection.md):
  --candidates            CANDIDATE: reuse discovery.py's DISCOVERY_QUERIES to find targets that
                          several distinct accounts reply to / quote / @mention.
                          Needs login (searchPosts returns 403 unauthenticated).
  --control-feed N        CONTROL: N seed posts sampled from a public feed (default: Bluesky
                          "Discover"), chosen WITHOUT any harassment signal, half from high-reply
                          posts (high engagement controls) and half at random.
  --control-author H      CONTROL: recent posts of the given account(s) (e.g. news orgs, scientists).
  --post-url URL          MANUAL: specific conversations (e.g. A2's five real cases).

For every seed post it stores the root, direct replies, quote-posts (paged) and, for
candidate targets, the @mentions found by search, plus API totals so truncation is visible.

Auth (optional; needed only for --candidates):
  export BSKY_HANDLE="you.bsky.social"; export BSKY_APP_PASSWORD="xxxx-xxxx-xxxx-xxxx"
Never put credentials in files.

Examples:
  python src/collect_data.py --control-feed 20 --run-id controls_v1
  python src/collect_data.py --post-url https://bsky.app/profile/<handle>/post/<rkey>
  python src/collect_data.py --candidates --max-candidates 15 --run-id cand_v1
Outputs: datasets/raw/<run_id>/{posts.jsonl,scenarios.jsonl,manifest.json,real_posts.csv}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from schema import POST_FIELDS  # noqa: E402

PUBLIC_APPVIEW = "https://public.api.bsky.app/xrpc"
AUTH_PDS = "https://bsky.social/xrpc"
DISCOVER_FEED = "at://did:plc:z72i7hdynmk6r22z27h6tvur/app.bsky.feed.generator/whats-hot"
QUOTE_PAGES = 3                  # same cap as discovery.py (≤300 quotes)
MIN_INTERVAL_S = 0.35            # polite client-side rate limit between network calls
# Bluesky moderation labels that mark content we must not collect (course policy).
EXCLUDE_LABELS = {"porn", "sexual", "nudity", "graphic-media", "gore", "csam", "!hide"}

try:   # reuse the teammate's discovery phrases when atproto is installed
    from discovery import DISCOVERY_QUERIES  # type: ignore  # noqa: E402
except Exception:   # discovery.py imports atproto at module level
    sys.path.insert(0, str(ROOT))
    DISCOVERY_QUERIES = ["main character", "go say hi", "look at this guy", "the replies",
                         "everyone go", "this you", "ratio", "imagine posting", "touch grass",
                         "log off", "nobody asked", "delete this", "clown", "get a load of"]


# ====================================================================== client
class XrpcClient:
    """Minimal XRPC client: optional auth, retries/back-off, disk cache, call accounting."""

    def __init__(self, cache_dir: Path | None, authed: bool = False, use_cache: bool = True):
        self.cache_dir = cache_dir
        self.use_cache = use_cache and cache_dir is not None
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "cs5342-pileon-eval/1.0 (read-only research client)"
        self.base = PUBLIC_APPVIEW
        self.stats = {"network_calls": 0, "cache_hits": 0, "bytes": 0, "errors": 0, "rate_limited": 0}
        self.calls_by_method = defaultdict(int)
        self._last = 0.0
        if authed:
            self._login()

    def _login(self):
        handle, pw = os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD")
        if not handle or not pw:
            sys.exit("Login requested but BSKY_HANDLE / BSKY_APP_PASSWORD are not set. "
                     "Export them in your shell (never commit them).")
        r = self.session.post(f"{AUTH_PDS}/com.atproto.server.createSession",
                              json={"identifier": handle, "password": pw}, timeout=20)
        if r.status_code != 200:
            sys.exit(f"Login failed: HTTP {r.status_code} {r.text[:200]}")
        self.session.headers["Authorization"] = f"Bearer {r.json()['accessJwt']}"
        self.base = AUTH_PDS          # PDS proxies app.bsky.* to the AppView
        self.stats["network_calls"] += 1

    def _cache_path(self, method: str, params: dict) -> Path:
        key = hashlib.sha256(json.dumps([method, params], sort_keys=True).encode()).hexdigest()[:24]
        return self.cache_dir / f"{method}.{key}.json"

    def get(self, method: str, params: dict, tries: int = 4) -> tuple[dict | None, str]:
        """Return (json or None, status) where status ∈ ok|not_found|blocked|auth_required|error."""
        cp = self._cache_path(method, params) if self.use_cache else None
        if cp and cp.exists():
            self.stats["cache_hits"] += 1
            return json.loads(cp.read_text()), "ok"
        for attempt in range(tries):
            wait = MIN_INTERVAL_S - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            try:
                r = self.session.get(f"{self.base}/{method}", params=params, timeout=30)
            except requests.RequestException:
                self.stats["errors"] += 1
                time.sleep(2 * (attempt + 1))
                continue
            self.stats["network_calls"] += 1
            self.calls_by_method[method] += 1
            self.stats["bytes"] += len(r.content)
            if r.status_code == 200:
                data = r.json()
                if cp:
                    cp.parent.mkdir(parents=True, exist_ok=True)
                    cp.write_text(json.dumps(data))
                return data, "ok"
            body = r.text[:300]
            if r.status_code == 429:
                self.stats["rate_limited"] += 1
                reset = r.headers.get("ratelimit-reset")
                sleep = max(5, int(reset) - int(time.time())) if reset and reset.isdigit() else 30 * (attempt + 1)
                time.sleep(min(sleep, 120))
                continue
            if r.status_code in (401, 403):
                return None, "auth_required"
            if r.status_code == 400 and ("NotFound" in body or "not found" in body.lower()):
                return None, "not_found"
            if "Blocked" in body:
                return None, "blocked"
            if r.status_code >= 500:
                time.sleep(2 * (attempt + 1))
                continue
            self.stats["errors"] += 1
            return None, f"error_{r.status_code}"
        self.stats["errors"] += 1
        return None, "error_retries_exhausted"


# ====================================================================== record helpers
def uri_to_url(uri: str) -> str:
    """at://did/app.bsky.feed.post/rkey -> https://bsky.app/profile/did/post/rkey (DID form, no handle)."""
    m = re.match(r"at://([^/]+)/app\.bsky\.feed\.post/([^/]+)", uri)
    return f"https://bsky.app/profile/{m.group(1)}/post/{m.group(2)}" if m else ""


def url_to_uri(client: XrpcClient, url: str) -> str | None:
    """Mirror of discovery.url_to_uri, but via XRPC so it needs no atproto SDK."""
    m = re.search(r"bsky\.app/profile/([^/]+)/post/([^/?#]+)", url or "")
    if not m:
        return None
    actor = m.group(1)
    if not actor.startswith("did:"):
        res, _ = client.get("com.atproto.identity.resolveHandle", {"handle": actor})
        if not res:
            return None
        actor = res["did"]
    return f"at://{actor}/app.bsky.feed.post/{m.group(2)}"


def embedded_uri(record: dict) -> str | None:
    """Same logic as discovery.embedded_uri, on raw JSON: URI of a quoted post, if any."""
    e = record.get("embed") or {}
    rec = e.get("record")
    if not rec:
        return None
    if "uri" in rec:
        return rec["uri"]
    return (rec.get("record") or {}).get("uri")


def mentioned_dids(record: dict) -> list[str]:
    return [f["did"] for facet in record.get("facets") or [] for f in facet.get("features", [])
            if f.get("$type", "").endswith("#mention") and f.get("did")]


def post_labels(post: dict) -> set[str]:
    return {lab.get("val", "") for lab in post.get("labels") or []}


def to_record(post: dict, kind: str, scenario_id: str, target_did: str, observed_at: str,
              method: str, parent: dict | None = None) -> dict:
    rec = post.get("record", {})
    reply_ref = (rec.get("reply") or {}).get("parent", {}).get("uri", "")
    return {
        "scenario_id": scenario_id, "post_id": post["uri"], "target_id": target_did,
        "author_id": (post.get("author") or {}).get("did", ""),
        "timestamp": rec.get("createdAt", ""), "text": rec.get("text", ""),
        "reply_to_id": reply_ref if kind == "reply" else "",
        "interaction_type": kind,
        "quoted_post_id": (embedded_uri(rec) or "") if kind == "quote" else "",
        "post_url": uri_to_url(post["uri"]),
        "parent_text": (parent or {}).get("record", {}).get("text", "") if parent else "",
        "collection_method": method, "observed_at": observed_at, "source": "real",
        "_reply_count": post.get("replyCount"), "_quote_count": post.get("quoteCount"),
        "_bsky_labels": sorted(post_labels(post)),
        "_has_embed": bool(rec.get("embed")),
    }


# ====================================================================== collection
def collect_thread(client: XrpcClient, uri: str, scenario_id: str, method: str,
                   observed_at: str, extra_items: list[dict] | None = None) -> tuple[list[dict], dict]:
    """Root + direct replies + quotes for one seed post. Returns (records, scenario meta)."""
    meta = {"scenario_id": scenario_id, "seed_uri": uri, "collection_method": method,
            "observed_at": observed_at, "fetch_status": {}, "excluded": False}
    th, st = client.get("app.bsky.feed.getPostThread", {"uri": uri, "depth": 1, "parentHeight": 0})
    meta["fetch_status"]["thread"] = st
    if not th or "post" not in th.get("thread", {}):
        return [], meta
    root = th["thread"]["post"]
    if post_labels(root) & EXCLUDE_LABELS:
        meta["excluded"] = True
        meta["exclusion_reason"] = f"moderation labels {sorted(post_labels(root) & EXCLUDE_LABELS)}"
        return [], meta
    target = root["author"]["did"]
    meta["target_id"] = target
    records = [to_record(root, "root", scenario_id, target, observed_at, method)]
    seen = {root["uri"]}
    for rep in th["thread"].get("replies") or []:
        p = rep.get("post")
        if not p or p["uri"] in seen:
            continue                      # blocked/not-found reply stubs have no "post"
        if post_labels(p) & EXCLUDE_LABELS:
            meta.setdefault("excluded_posts", 0)
            meta["excluded_posts"] += 1
            continue
        seen.add(p["uri"])
        records.append(to_record(p, "reply", scenario_id, target, observed_at, method, parent=root))
    cursor = None
    for _ in range(QUOTE_PAGES):
        params = {"uri": uri, "limit": 100}
        if cursor:
            params["cursor"] = cursor
        q, st = client.get("app.bsky.feed.getQuotes", params)
        meta["fetch_status"]["quotes"] = st
        if not q or not q.get("posts"):
            break
        for p in q["posts"]:
            if p["uri"] not in seen and not (post_labels(p) & EXCLUDE_LABELS):
                seen.add(p["uri"])
                records.append(to_record(p, "quote", scenario_id, target, observed_at, method, parent=root))
        cursor = q.get("cursor")
        if not cursor:
            break
    for it in extra_items or []:      # e.g. mentions found by search
        if it["post_id"] not in seen:
            seen.add(it["post_id"])
            it.update(scenario_id=scenario_id, target_id=target)
            records.append(it)
    n_rep = sum(r["interaction_type"] == "reply" for r in records)
    n_quo = sum(r["interaction_type"] == "quote" for r in records)
    meta.update({
        "api_reply_count": root.get("replyCount"), "api_quote_count": root.get("quoteCount"),
        "fetched_replies": n_rep, "fetched_quotes": n_quo,
        "truncated": bool((root.get("replyCount") or 0) > n_rep or (root.get("quoteCount") or 0) > n_quo),
        "mentions_collected": any(r["interaction_type"] == "mention" for r in records),
        "threadgated": bool(th["thread"].get("threadgate") or root.get("threadgate")),
    })
    return records, meta


def enrich_relationships(client: XrpcClient, records: list[dict]) -> None:
    """Fill author_relationship_to_target from the PUBLIC follow graph; 'unknown' on failure."""
    by_target = defaultdict(set)
    for r in records:
        if r["author_id"] and r["author_id"] != r["target_id"]:
            by_target[r["target_id"]].add(r["author_id"])
    rel = {}
    for target, others in by_target.items():
        others = sorted(others)
        for i in range(0, len(others), 30):
            res, st = client.get("app.bsky.graph.getRelationships", {"actor": target, "others": others[i:i + 30]})
            for x in (res or {}).get("relationships", []):
                if "did" not in x:
                    continue
                following, followed_by = bool(x.get("following")), bool(x.get("followedBy"))
                rel[(target, x["did"])] = ("mutual" if following and followed_by else
                                           "following" if following else
                                           "follower" if followed_by else "none")
    for r in records:
        if r["author_id"] == r["target_id"]:
            r["author_relationship_to_target"] = "self"
        else:   # NOT "none" when the lookup failed: unknown is not evidence of strangers
            r["author_relationship_to_target"] = rel.get((r["target_id"], r["author_id"]), "unknown")


def seeds_from_feed(client: XrpcClient, n: int, rng: random.Random, feed: str = DISCOVER_FEED,
                    min_replies: int = 5) -> list[str]:
    """Control seeds: half from high-reply posts, half uniformly at random. No hostility signal used."""
    pool, cursor = [], None
    for _ in range(5):
        params = {"feed": feed, "limit": 100}
        if cursor:
            params["cursor"] = cursor
        res, st = client.get("app.bsky.feed.getFeed", params)
        if not res:
            print(f"  feed fetch failed: {st}")
            break
        pool += [f["post"] for f in res.get("feed", []) if not (post_labels(f["post"]) & EXCLUDE_LABELS)]
        cursor = res.get("cursor")
        if not cursor or len(pool) >= 4 * n:
            break
    pool = list({p["uri"]: p for p in pool}.values())
    busy = [p["uri"] for p in pool if (p.get("replyCount") or 0) >= min_replies]
    rng.shuffle(busy)
    chosen = busy[: n // 2]
    rest = [p["uri"] for p in pool if p["uri"] not in chosen]
    rng.shuffle(rest)
    return chosen + rest[: n - len(chosen)]


def seeds_from_authors(client: XrpcClient, actors: list[str], per_author: int) -> list[str]:
    out = []
    for a in actors:
        res, st = client.get("app.bsky.feed.getAuthorFeed", {"actor": a, "limit": per_author,
                                                             "filter": "posts_no_replies"})
        out += [f["post"]["uri"] for f in (res or {}).get("feed", []) if "reason" not in f]
    return out


def candidate_seeds(client: XrpcClient, queries: list[str], min_hits: int, max_candidates: int,
                    pages: int, observed_at: str) -> list[tuple[str, list[dict]]]:
    """Reuses discovery.py's discovery idea: targets hit by ≥min_hits distinct authors via search.

    Returns [(seed_uri, mention_items)], where mention targets become a seed of the target's
    latest post with the mentions attached.
    """
    post_hits, mention_hits = defaultdict(set), defaultdict(dict)
    for q in queries:
        cursor = None
        for _ in range(pages):
            params = {"q": q, "limit": 100, "sort": "latest"}
            if cursor:
                params["cursor"] = cursor
            res, st = client.get("app.bsky.feed.searchPosts", params)
            if st == "auth_required":
                sys.exit("searchPosts needs login: set BSKY_HANDLE/BSKY_APP_PASSWORD (see docs/data_collection.md)")
            if not res or not res.get("posts"):
                break
            for p in res["posts"]:
                rec = p.get("record", {})
                parent = (rec.get("reply") or {}).get("parent", {}).get("uri")
                quoted = embedded_uri(rec)
                if parent:
                    post_hits[parent].add(p["author"]["did"])
                if quoted:
                    post_hits[quoted].add(p["author"]["did"])
                if not parent and not quoted:
                    for d in mentioned_dids(rec):
                        if d != p["author"]["did"]:
                            mention_hits[d][p["author"]["did"]] = to_record(
                                p, "mention", "", d, observed_at, "candidate_search")
            cursor = res.get("cursor")
            if not cursor:
                break
    seeds = [(u, []) for u, a in sorted(post_hits.items(), key=lambda x: -len(x[1])) if len(a) >= min_hits]
    for d, items in sorted(mention_hits.items(), key=lambda x: -len(x[1])):
        if len(items) < max(min_hits, 3):
            continue
        res, _ = client.get("app.bsky.feed.getAuthorFeed", {"actor": d, "limit": 1, "filter": "posts_no_replies"})
        feed = (res or {}).get("feed", [])
        if feed:
            seeds.append((feed[0]["post"]["uri"], list(items.values())))
    return seeds[:max_candidates]


# ====================================================================== export
def pseudonymize(value: str, salt: str) -> str:
    if not value:
        return value
    return "anon:" + hashlib.sha256((salt + value).encode()).hexdigest()[:12]


def export_csv(records: list[dict], path: Path, pseudo_salt: str | None = None) -> None:
    """Write records in the data.csv column order with labels left BLANK (to be annotated)."""
    import csv
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=POST_FIELDS)
        w.writeheader()
        for r in records:
            row = {c: r.get(c, "") for c in POST_FIELDS}
            row.update(ground_truth="", personal_attack="", directed_at_target="", category="",
                       bucket="", split="", label_source="pending", group_id=r["scenario_id"],
                       stress_tags=";".join(t for t in ("truncated",) if r.get("_truncated")))
            row["author_relationship_to_target"] = r.get("author_relationship_to_target", "unknown")
            if pseudo_salt:
                for c in ("target_id", "author_id"):
                    row[c] = pseudonymize(row[c], pseudo_salt)
                row["post_url"] = ""
            w.writerow(row)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--post-url", action="append", default=[])
    ap.add_argument("--urls-file", help="text file with one post URL per line")
    ap.add_argument("--control-feed", type=int, default=0, help="number of control seeds from a public feed")
    ap.add_argument("--feed-uri", default=DISCOVER_FEED)
    ap.add_argument("--control-author", action="append", default=[], help="handle or DID (repeatable)")
    ap.add_argument("--per-author", type=int, default=5)
    ap.add_argument("--candidates", action="store_true", help="search-based candidates (needs login)")
    ap.add_argument("--query", action="append", help="override discovery phrases")
    ap.add_argument("--min-hits", type=int, default=3)
    ap.add_argument("--max-candidates", type=int, default=15)
    ap.add_argument("--search-pages", type=int, default=2)
    ap.add_argument("--no-enrich", action="store_true", help="skip public follow-graph lookup")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--pseudonymize", action="store_true",
                    help="hash DIDs and drop URLs in the CSV export (for sharing outside the team)")
    ap.add_argument("--seed", type=int, default=5342)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--dry-run", action="store_true", help="check connectivity/auth only")
    args = ap.parse_args()

    observed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    run_id = args.run_id or "run_" + observed_at.replace(":", "").replace("-", "")
    out = ROOT / "datasets" / "raw" / run_id
    client = XrpcClient(ROOT / "datasets" / "raw" / "cache", authed=args.candidates,
                        use_cache=not args.no_cache)
    if args.dry_run:
        res, st = client.get("app.bsky.actor.getProfile", {"actor": "bsky.app"})
        print(f"public AppView reachable: {st == 'ok'}; authenticated: {'Authorization' in client.session.headers}")
        return
    rng = random.Random(args.seed)

    seeds: list[tuple[str, str, list]] = []          # (uri, method, extra mention items)
    urls = args.post_url + (Path(args.urls_file).read_text().split() if args.urls_file else [])
    for u in urls:
        uri = url_to_uri(client, u)
        if uri:
            seeds.append((uri, "manual_url", []))
        else:
            print(f"  could not resolve {u}")
    if args.control_feed:
        seeds += [(u, "control_feed", []) for u in seeds_from_feed(client, args.control_feed, rng, args.feed_uri)]
    if args.control_author:
        seeds += [(u, "control_author", []) for u in seeds_from_authors(client, args.control_author, args.per_author)]
    if args.candidates:
        cands = candidate_seeds(client, args.query or DISCOVERY_QUERIES, args.min_hits,
                                args.max_candidates, args.search_pages, observed_at)
        seeds += [(u, "candidate_search", m) for u, m in cands]
    if not seeds:
        ap.error("nothing to collect: give --post-url, --control-feed, --control-author or --candidates")

    out.mkdir(parents=True, exist_ok=True)
    all_records, metas, done = [], [], set()
    for n, (uri, method, extra) in enumerate(seeds):
        if uri in done:
            continue                                  # dedupe seeds across strategies
        done.add(uri)
        sid = f"R{hashlib.sha1(run_id.encode()).hexdigest()[:5]}_{n:03d}"
        recs, meta = collect_thread(client, uri, sid, method, observed_at, extra)
        if meta.get("excluded") or not recs:
            print(f"  [{method}] {uri[:60]}… skipped ({meta.get('exclusion_reason') or meta['fetch_status']})")
            metas.append(meta)
            continue
        for r in recs:
            r["_truncated"] = meta.get("truncated", False)
        all_records += recs
        metas.append(meta)
        print(f"  [{method}] {sid}: {len(recs)} posts (replies {meta['fetched_replies']}/{meta['api_reply_count']}, "
              f"quotes {meta['fetched_quotes']}/{meta['api_quote_count']}, truncated={meta['truncated']})")

    # global dedupe by stable post URI (a post can appear under two seeds)
    uniq = {}
    for r in all_records:
        uniq.setdefault(r["post_id"], r)
    dup_count = len(all_records) - len(uniq)
    all_records = list(uniq.values())
    if not args.no_enrich:
        enrich_relationships(client, all_records)

    with (out / "posts.jsonl").open("w") as f:
        for r in all_records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with (out / "scenarios.jsonl").open("w") as f:
        for m in metas:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
    export_csv(all_records, out / "real_posts.csv", pseudo_salt=run_id if args.pseudonymize else None)
    manifest = {
        "run_id": run_id, "observed_at": observed_at, "args": vars(args),
        "seeds": len(seeds), "scenarios_collected": sum(1 for m in metas if not m.get("excluded") and m.get("target_id")),
        "posts": len(all_records), "duplicates_removed": dup_count,
        "api": {**client.stats, "by_method": dict(client.calls_by_method)},
        "authenticated": "Authorization" in client.session.headers,
        "note": "Real public posts. Labels are BLANK until two annotators label them "
                "(python src/annotation.py make-queue --real ...). Do not publish handles.",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"\n{manifest['scenarios_collected']} scenarios, {len(all_records)} posts "
          f"({dup_count} duplicates removed) -> {out.relative_to(ROOT)}")
    print(f"API: {client.stats['network_calls']} network calls, {client.stats['cache_hits']} cache hits, "
          f"{client.stats['bytes'] / 1e6:.2f} MB, {client.stats['rate_limited']} rate-limited")


if __name__ == "__main__":
    main()
