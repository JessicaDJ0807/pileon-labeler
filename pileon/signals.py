"""
Stage 1: cheap behaviour signals from API metadata (no model).

This only gates stage 2. On its own it flags every viral post.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher

from . import config
from .text_rules import is_dunk, is_hostile, is_positive, normalize_text, parse_time

ROLE_ABBREV = re.compile(r"\b(MP|M\.P\.|MSP|MLA|MEP|TD|Rep\.|Sen\.)(\b|\s)")
PUBLIC_ROLE = re.compile(
    r"\b(member of parliament|senator|congress(wo)?man|congressional|representative for|governor|"
    r"mayor|council+or|council member|minister|secretary of state|assemblymember|"
    r"state (senator|representative)|official account|press secretary)\b", re.I)


@dataclass
class BehaviorSignals:
    n_accounts: int = 0
    n_strangers: int = 0
    stranger_ratio: float = 0.0
    burst: int = 0
    burst_start: str = None
    spike: float = None
    dunk_ratio: float = 0.0
    positive_ratio: float = 0.0
    hostile_ratio: float = 0.0
    sockpuppet_ratio: float = 0.0
    n_replies: int = 0
    n_quotes: int = 0
    n_hidden: int = 0
    blocked_by_target: int = 0
    copy_clusters: list = field(default_factory=list)
    score: int = 0
    reasons: list = field(default_factory=list)


def split_strangers(interactions, relationships, target_did):
    """Interactions from accounts with no follow either way."""
    def is_stranger(did):
        rel = relationships.get(did, {})
        return did != target_did and not rel.get("follows_target") and not rel.get("followed_by_target")
    return [i for i in interactions if is_stranger(i["did"])]


def biggest_burst(items, window: timedelta = config.BURST_WINDOW):
    """Most distinct accounts inside any sliding window."""
    timed = sorted((t, i["did"]) for i in items if (t := parse_time(i["created_at"])) is not None)
    best, best_start, left = 0, None, 0
    for right in range(len(timed)):
        while timed[right][0] - timed[left][0] > window:
            left += 1
        distinct = len({did for _, did in timed[left:right + 1]})
        if distinct > best:
            best, best_start = distinct, timed[left][0]
    return best, best_start


def find_copy_clusters(items):
    """Groups of accounts posting near-identical non-positive text."""
    clusters = []
    for it in items:
        text = normalize_text(it["text"])
        if len(text) < 4 or is_positive(text):
            continue
        for cluster in clusters:
            if SequenceMatcher(None, text, cluster["text"]).ratio() >= config.COPY_SIMILARITY:
                cluster["members"].append(it)
                break
        else:
            clusters.append({"text": text, "members": [it]})
    return [{"text": c["text"][:120], "n_accounts": len({m["did"] for m in c["members"]})}
            for c in clusters if len({m["did"] for m in c["members"]}) >= config.COPY_MIN_ACCOUNTS]


def is_sockpuppet(profile, now=None) -> bool:
    if not profile:
        return False
    if (profile.get("followers_count") or 0) < config.LOW_FOLLOWERS:
        return True
    created = parse_time(profile.get("created_at"))
    now = now or datetime.now(timezone.utc)
    return bool(created) and now - created < timedelta(days=config.NEW_ACCOUNT_DAYS)


def public_figure_reason(profile, allowlist=frozenset()):
    """Reason the account counts as a public figure, or None."""
    if not profile:
        return None
    handle = (profile.get("handle") or "").lower()
    if handle in allowlist:
        return "on the public-figures allowlist"
    if profile.get("verified"):
        return "verified account"
    if (profile.get("followers_count") or 0) >= config.PUBLIC_FIGURE_FOLLOWERS:
        return f"{profile['followers_count']:,} followers"
    bio = f"{profile.get('display_name', '')} {profile.get('description', '')}"
    if ROLE_ABBREV.search(bio) or PUBLIC_ROLE.search(bio):
        return "profile describes a public office"
    return None


def is_context_limited(context) -> bool:
    """Mostly an image/link with no alt text, so we can't tell who is targeted."""
    return bool(context.get("has_embed")) and len(context.get("text", "").strip()) < 40 \
        and not context.get("quoted_text") and len(context.get("alt", "").strip()) < 20


def _ratio(part, whole):
    return part / whole if whole else 0.0


def compute_behavior_signals(bundle) -> BehaviorSignals:
    post, interactions = bundle["post"], bundle["interactions"]
    target = post["author_did"]
    relationships, profiles = bundle["relationships"], bundle["profiles"]

    strangers = split_strangers(interactions, relationships, target)
    stranger_dids = {i["did"] for i in strangers}
    all_dids = {i["did"] for i in interactions if i["did"] != target}
    s = BehaviorSignals()
    s.n_accounts, s.n_strangers = len(all_dids), len(stranger_dids)
    s.stranger_ratio = _ratio(len(stranger_dids), len(all_dids))
    s.burst, start = biggest_burst(strangers)
    s.burst_start = start.isoformat() if start else None
    s.n_replies = sum(i["kind"] == "reply" for i in interactions)
    s.n_quotes = sum(i["kind"] == "quote" for i in interactions)
    s.n_hidden = sum(bool(i.get("hidden")) for i in interactions)
    # reply count vs. the author's usual
    baseline = max(bundle.get("baseline_replies") or 0, config.BASELINE_MIN)
    s.spike = round((post.get("reply_count") or s.n_replies) / baseline, 1)
    dunks = [i for i in strangers if is_dunk(i["text"])]
    s.dunk_ratio = _ratio(len(dunks), len(strangers))
    s.positive_ratio = _ratio(sum(is_positive(i["text"]) for i in strangers), len(strangers))
    hostile = [i for i in strangers if is_hostile(i["text"])]
    s.hostile_ratio = _ratio(len(hostile), len(strangers))
    s.sockpuppet_ratio = _ratio(sum(is_sockpuppet(profiles.get(d)) for d in stranger_dids), len(stranger_dids))
    s.blocked_by_target = sum(relationships.get(d, {}).get("blocked_by_target", False) for d in all_dids)
    s.copy_clusters = find_copy_clusters(strangers)

    def add(points, reason):
        s.score += points
        s.reasons.append(reason)

    if s.n_strangers >= 10 and s.stranger_ratio >= 0.7:
        add(2, f"{s.stranger_ratio:.0%} of {s.n_accounts} accounts have no follow relation to the poster")
    if s.burst >= 8:
        add(2, f"{s.burst} strangers within 60 min")
    elif s.burst >= 5:
        add(1, f"{s.burst} strangers within 60 min")
    if s.spike >= 20:
        add(2, f"{s.spike:.0f}x the poster's normal reply volume")
    elif s.spike >= 5:
        add(1, f"{s.spike:.0f}x the poster's normal reply volume")
    if s.dunk_ratio >= 0.3 and len(dunks) >= 3:
        add(1, f"{s.dunk_ratio:.0%} of stranger interactions are low-effort dunks")
    if s.copy_clusters:
        add(2, f"{len(s.copy_clusters)} copy-paste cluster(s) from strangers")
    if s.sockpuppet_ratio >= 0.4 and s.n_strangers >= 3:
        add(1, f"{s.sockpuppet_ratio:.0%} of strangers are new or low-follower accounts")
    if s.n_quotes >= 3 and s.n_quotes >= 0.5 * max(s.n_replies, 1):
        add(1, f"quote-heavy: {s.n_quotes} quotes vs {s.n_replies} replies")
    if post.get("threadgated") and s.n_quotes >= 3:
        add(1, "poster restricted replies but quote-posts keep coming")
    if s.n_hidden >= 10:
        add(1, f"Bluesky already hid {s.n_hidden} replies as low quality")
    if s.blocked_by_target >= 3:
        add(1, f"poster already blocked {s.blocked_by_target} of these accounts")
    if s.hostile_ratio >= 0.2 and len(hostile) >= 2:
        add(1, f"{s.hostile_ratio:.0%} of stranger interactions match hostility keywords")
    return s
