"""
Bluesky API access. Responses are turned into plain dicts and cached on disk.

Cache modes:
  auto   - use the fixture if it exists, otherwise fetch and save it
  live   - always fetch
  replay - fixtures only, no network
"""

import gzip
import hashlib
import json
import logging
import re
import statistics
import time
from dataclasses import dataclass
from pathlib import Path

from .config import BASELINE_POSTS, QUOTE_PAGES

log = logging.getLogger(__name__)

POST_URL = re.compile(r"bsky\.app/profile/([^/]+)/post/([^/?#]+)")
CACHE_MODES = ("auto", "live", "replay")


class CacheMiss(RuntimeError):
    pass


@dataclass
class NetworkStats:
    api_calls: int = 0
    approx_bytes: int = 0
    cache_hits: int = 0

    def snapshot(self):
        return NetworkStats(self.api_calls, self.approx_bytes, self.cache_hits)


def post_url(handle: str, uri: str) -> str:
    return f"https://bsky.app/profile/{handle}/post/{uri.split('/')[-1]}"


def embedded_uri(record):
    """URI of the quoted post, if any."""
    embed = getattr(record, "embed", None)
    rec = getattr(embed, "record", None) if embed is not None else None
    if rec is None:
        return None
    if hasattr(rec, "uri"):
        return rec.uri
    return getattr(getattr(rec, "record", None), "uri", None)   # recordWithMedia


def post_context(post_view) -> dict:
    """Post text plus quoted post and alt text."""
    context = {
        "author": getattr(post_view.author, "handle", ""),
        "text": re.sub(r"\s+", " ", getattr(post_view.record, "text", "") or ""),
        "quoted_author": None, "quoted_text": "", "alt": "", "has_embed": False,
    }
    embed = getattr(post_view, "embed", None)
    if embed is None:
        return context
    context["has_embed"] = True
    rec = getattr(embed, "record", None)
    if rec is not None and not hasattr(rec, "author"):
        rec = getattr(rec, "record", rec)
    if rec is not None and hasattr(rec, "author"):
        context["quoted_author"] = rec.author.handle
        context["quoted_text"] = re.sub(r"\s+", " ", getattr(getattr(rec, "value", None), "text", "") or "")
    media = getattr(embed, "media", None) or embed
    alts = [getattr(img, "alt", "") or "" for img in (getattr(media, "images", None) or [])]
    external = getattr(media, "external", None)
    if external is not None:
        alts.append(f"{getattr(external, 'title', '')} {getattr(external, 'description', '')}")
    if getattr(media, "alt", None):
        alts.append(media.alt)
    context["alt"] = " | ".join(a for a in alts if a.strip())
    return context


def normalize_post(post_view) -> dict:
    record = post_view.record
    reply = getattr(record, "reply", None)
    handle = post_view.author.handle
    return {
        "uri": post_view.uri,
        "cid": post_view.cid,
        "url": post_url(handle, post_view.uri),
        "author_did": post_view.author.did,
        "author_handle": handle,
        "text": getattr(record, "text", "") or "",
        "created_at": getattr(record, "created_at", None) or getattr(post_view, "indexed_at", None),
        "reply_parent_uri": reply.parent.uri if reply else None,
        "reply_root_uri": reply.root.uri if reply else None,
        "quoted_uri": embedded_uri(record),
        "reply_count": post_view.reply_count or 0,
        "quote_count": getattr(post_view, "quote_count", 0) or 0,
        "threadgated": getattr(post_view, "threadgate", None) is not None,
        "context": post_context(post_view),
    }


def to_interaction(post: dict, kind: str, hidden: bool = False) -> dict:
    return {"kind": kind, "uri": post["uri"], "url": post["url"], "did": post["author_did"],
            "handle": post["author_handle"], "text": post["text"],
            "created_at": post["created_at"], "hidden": hidden}


def normalize_profile(profile) -> dict:
    verification = getattr(profile, "verification", None)
    return {
        "did": profile.did,
        "handle": profile.handle,
        "display_name": getattr(profile, "display_name", None) or "",
        "description": getattr(profile, "description", None) or "",
        "followers_count": getattr(profile, "followers_count", None) or 0,
        "created_at": getattr(profile, "created_at", None),
        "verified": getattr(verification, "verified_status", None) == "valid",
    }


def _response_size(response) -> int:
    try:
        return len(response.model_dump_json())
    except Exception:  # noqa: BLE001
        return 0


class BlueskyGateway:
    def __init__(self, client, cache_dir, mode: str = "auto", quote_pages: int = QUOTE_PAGES):
        if mode not in CACHE_MODES:
            raise ValueError(f"cache mode must be one of {CACHE_MODES}")
        if mode != "replay" and client is None:
            raise ValueError("a logged-in atproto Client is required unless mode='replay'")
        self.client = client
        self.mode = mode
        self.cache_dir = Path(cache_dir)
        self.quote_pages = quote_pages
        self.stats = NetworkStats()
        self._memo = {}

    def _cache_path(self, namespace: str, key: str) -> Path:
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:24]
        return self.cache_dir / namespace / f"{digest}.json.gz"

    def _cached(self, namespace: str, key: str, fetch):
        memo_key = (namespace, key)
        if memo_key in self._memo:
            return self._memo[memo_key]
        path = self._cache_path(namespace, key)
        if self.mode != "live" and path.exists():
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                value = json.load(fh)["value"]
            self.stats.cache_hits += 1
        elif self.mode == "replay":
            raise CacheMiss(f"no fixture for {namespace}:{key} in {self.cache_dir} "
                            f"(run once with --mode auto to record it)")
        else:
            value = fetch()
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            with gzip.open(tmp, "wt", encoding="utf-8") as fh:
                json.dump({"key": key, "value": value}, fh, ensure_ascii=False, default=str)
            tmp.replace(path)
        self._memo[memo_key] = value
        return value

    def _call(self, fn, params, tries: int = 4):
        # returns None for not found / blocked
        for attempt in range(tries):
            try:
                self.stats.api_calls += 1
                response = fn(params)
                self.stats.approx_bytes += _response_size(response)
                return response
            except Exception as exc:  # noqa: BLE001
                message = str(exc)
                if "NotFound" in message or "not found" in message.lower() or "Blocked" in message:
                    return None
                if "RateLimit" in message or "429" in message:
                    wait = 30 * (attempt + 1)
                    log.warning("rate limited, sleeping %ss", wait)
                    time.sleep(wait)
                    continue
                if attempt == tries - 1:
                    log.warning("API error: %s", message[:160])
                    return None
                time.sleep(2)
        return None

    def url_to_uri(self, url: str) -> str:
        """https://bsky.app/profile/<handle>/post/<rkey> -> at://<did>/app.bsky.feed.post/<rkey>"""
        match = POST_URL.search(url or "")
        if not match:
            raise ValueError(f"not a Bluesky post URL: {url!r}")
        handle, rkey = match.groups()

        def fetch():
            if handle.startswith("did:"):
                return handle
            resolved = self._call(lambda p: self.client.resolve_handle(p["handle"]), {"handle": handle})
            return getattr(resolved, "did", None)

        did = self._cached("resolve", handle, fetch)
        if not did:
            raise ValueError(f"could not resolve handle {handle!r}")
        return f"at://{did}/app.bsky.feed.post/{rkey}"

    def get_post(self, uri: str):
        def fetch():
            res = self._call(self.client.app.bsky.feed.get_posts, {"uris": [uri]})
            posts = getattr(res, "posts", None) or []
            return normalize_post(posts[0]) if posts else None
        return self._cached("post", uri, fetch)

    def get_interactions(self, uri: str) -> list:
        """Direct replies (including hidden ones) and quotes."""
        def fetch():
            items, seen = [], set()

            def add_reply(post_view, hidden=False):
                post = normalize_post(post_view)
                if post["uri"] in seen or (post["reply_parent_uri"] and post["reply_parent_uri"] != uri):
                    return
                seen.add(post["uri"])
                items.append(to_interaction(post, "reply", hidden))

            # "other" = replies Bluesky hid behind "Show more replies"
            unspecced = self.client.app.bsky.unspecced
            v2 = self._call(unspecced.get_post_thread_v2,
                            {"anchor": uri, "above": False, "below": 1, "branching_factor": 1})
            for node in (getattr(v2, "thread", None) or []):
                pv = getattr(getattr(node, "value", None), "post", None)
                if pv is not None and getattr(node, "depth", 0) == 1:
                    add_reply(pv)
            other = self._call(unspecced.get_post_thread_other_v2, {"anchor": uri})
            for node in (getattr(other, "thread", None) or []):
                pv = getattr(getattr(node, "value", None), "post", None)
                if pv is not None:
                    add_reply(pv, hidden=True)
            if v2 is None:  # fall back to the old thread API
                thread = self._call(self.client.app.bsky.feed.get_post_thread, {"uri": uri, "depth": 1})
                for node in (getattr(getattr(thread, "thread", None), "replies", None) or []):
                    if getattr(node, "post", None) is not None:
                        add_reply(node.post)
            items.extend(self._quotes(uri, self.quote_pages))
            return items
        return self._cached("interactions", uri, fetch)

    def _quotes(self, uri: str, pages: int) -> list:
        quotes, cursor = [], None
        for _ in range(pages):
            params = {"uri": uri, "limit": 100}
            if cursor:
                params["cursor"] = cursor
            res = self._call(self.client.app.bsky.feed.get_quotes, params)
            if not res or not res.posts:
                break
            quotes += [to_interaction(normalize_post(p), "quote") for p in res.posts]
            cursor = res.cursor
            if not cursor:
                break
        return quotes

    def get_profiles(self, dids) -> dict:
        dids = sorted(set(dids))

        def fetch():
            out = {}
            for i in range(0, len(dids), 25):
                res = self._call(self.client.app.bsky.actor.get_profiles, {"actors": dids[i:i + 25]})
                for profile in (getattr(res, "profiles", None) or []):
                    out[profile.did] = normalize_profile(profile)
            return out
        return self._cached("profiles", "|".join(dids), fetch)

    def get_relationships(self, target_did: str, dids) -> dict:
        """did -> {follows_target, followed_by_target, blocked_by_target}"""
        dids = sorted(d for d in set(dids) if d != target_did)

        def fetch():
            out = {}
            for i in range(0, len(dids), 30):
                res = self._call(self.client.app.bsky.graph.get_relationships,
                                 {"actor": target_did, "others": dids[i:i + 30]})
                for rel in (getattr(res, "relationships", None) or []):
                    if not getattr(rel, "did", None):
                        continue
                    out[rel.did] = {
                        "followed_by_target": bool(getattr(rel, "following", None)),
                        "follows_target": bool(getattr(rel, "followed_by", None)),
                        "blocked_by_target": bool(getattr(rel, "blocking", None)),
                    }
            return out
        return self._cached("relationships", target_did + "|" + "|".join(dids), fetch)

    def get_baseline_replies(self, author_did: str, exclude_uri: str = "") -> float:
        """Median reply count on the author's recent posts."""
        def fetch():
            res = self._call(self.client.app.bsky.feed.get_author_feed,
                             {"actor": author_did, "limit": BASELINE_POSTS, "filter": "posts_no_replies"})
            counts = [item.post.reply_count or 0 for item in (getattr(res, "feed", None) or [])
                      if item.post.author.did == author_did and item.post.uri != exclude_uri]
            return statistics.median(counts) if counts else 0
        return self._cached("baseline", author_did + "|" + exclude_uri, fetch)

    def get_bundle(self, uri: str):
        post = self.get_post(uri)
        if post is None:
            return None
        interactions = self.get_interactions(uri)
        target = post["author_did"]
        relationships = self.get_relationships(target, [i["did"] for i in interactions])
        strangers = {i["did"] for i in interactions if i["did"] != target
                     and not relationships.get(i["did"], {}).get("follows_target")
                     and not relationships.get(i["did"], {}).get("followed_by_target")}
        return {
            "post": post,
            "interactions": interactions,
            "relationships": relationships,
            "profiles": self.get_profiles(strangers | {target}),
            "baseline_replies": self.get_baseline_replies(target, uri),
        }

    def get_history(self, author_did: str, n_posts: int, exclude_uri: str) -> list:
        """Author's other recent posts with their replies and quotes."""
        def fetch():
            res = self._call(self.client.app.bsky.feed.get_author_feed,
                             {"actor": author_did, "limit": n_posts, "filter": "posts_no_replies"})
            history = []
            for item in (getattr(res, "feed", None) or []):
                pv = item.post
                if pv.author.did != author_did or pv.uri == exclude_uri:
                    continue
                post = normalize_post(pv)
                thread = self._call(self.client.app.bsky.feed.get_post_thread, {"uri": pv.uri, "depth": 1})
                replies = [to_interaction(normalize_post(n.post), "reply")
                           for n in (getattr(getattr(thread, "thread", None), "replies", None) or [])
                           if getattr(n, "post", None) is not None]
                history.append({"post": post, "interactions": replies + self._quotes(pv.uri, 1)})
            return history
        return self._cached("history", f"{author_did}|{n_posts}|{exclude_uri}", fetch)
