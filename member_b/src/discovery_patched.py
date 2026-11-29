"""
PATCHED COPY of ../discovery.py maintained by Member B (see docs/discovery_review.md).
Only two bug fixes are applied (score_swarm `main` UnboundLocalError; tz-naive timestamps).
The original discovery.py is left unmodified.

Coordinated harassment finder for Bluesky (v4: BEHAVIOR + DIRECTEDNESS).

v4 adds stage 2: a local zero-shot NLI model labels who each stranger attacks
(the poster / a third party / supports / neutral). v3 alone flagged viral posts.
  pip install transformers torch     # stage 2 model, runs on CPU

Why v3:
  Bluesky already down-ranks individually toxic replies (Oct 2025 toxicity model) and
  gives users per-post tools (hide reply, detach quote, followers-only replies).
  What those do NOT cover is the *aggregate pattern*: many strangers swarming one
  person, where each single reply ("lol", "this you?", "👀", "ratio") looks harmless,
  plus pile-ons that come in through @mentions and quote-posts (bypassing reply
  controls), and the same group of accounts showing up again and again.

So toxicity is only a BONUS here. Core signals:
  1. stranger_ratio     - share of interacting accounts with no follow relation to the target
  2. stranger_burst     - distinct strangers interacting within 60 minutes
  3. spike              - interactions vs. the target's own normal reply count
  4. dunk_ratio         - short / emoji / "ratio" / "this you" style replies from strangers
  5. copy_cluster       - 3+ strangers posting near-identical non-positive text
  6. sockpuppet_ratio   - strangers that are new (<30d) or have few followers
  7. quote_pile         - lots of quote-posts relative to replies (dunk via quote)
  8. control_bypass     - target set reply restrictions, but quotes/mentions keep coming
  9. target_blocked     - target has already blocked several of the interacting accounts
 10. hostility (bonus)  - keyword rules or Detoxify (--use-model)
Cross-post signals:
  - repeat_attackers    (--target mode) strangers that appear on 3+ of the target's posts
  - crews               (--discover mode) groups of accounts that show up together on
                        2+ DIFFERENT targets (brigade crews moving as a group)

Setup:
  pip install atproto            # optional: pip install detoxify
  export BSKY_HANDLE="yourname.bsky.social"
  export BSKY_APP_PASSWORD='xxxx-xxxx-xxxx-xxxx'

Usage:
  python find_coordinated_harassment.py --discover               # loop until 10 found
  python find_coordinated_harassment.py --discover --want 10 --min-score 5
  python find_coordinated_harassment.py --post-url https://bsky.app/profile/<h>/post/<rkey>
  python find_coordinated_harassment.py --target someone.bsky.social --posts 25
"""

import argparse
import json
import os
import random
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from itertools import combinations

from atproto import Client

# ------------------------------------------------------------------ config
WINDOW = timedelta(minutes=60)
MIN_STRANGERS = 5            # gate: fewer strangers than this -> not a swarm
SIMILARITY = 0.75
NEW_ACCOUNT_DAYS = 30
LOW_FOLLOWERS = 15
PUBLIC_FIGURE_FOLLOWERS = 50_000
REPEAT_MIN_POSTS = 3
CREW_MIN_TARGETS = 2
CREW_MIN_SIZE = 3
CREW_ARRIVAL_WINDOW = timedelta(minutes=30)   # crew members arrive close together
DIRECTED_SAMPLE = 60          # stranger interactions sent to the NLI model per post
MASS_ATTACKERS = 30          # estimated strangers attacking the poster -> pile-on even if ratio is low
HIDDEN_SAMPLE = 30           # always classify up to this many Bluesky-hidden replies
DIRECTED_GATE = 0.25          # below this share attacking the poster -> not harassment
QUOTE_PAGES = 3               # up to 300 quotes per post
DEFAULT_NLI = "MoritzLaurer/deberta-v3-base-zeroshot-v2.0"

# Discovery: phrases used to SEND people at someone, or low-effort dunks.
# Most are not toxic on their own, which is exactly the gap we target.
DISCOVERY_QUERIES = [
    "main character", "today's main character", "go say hi", "look at this guy",
    "look at this person", "the replies", "everyone go", "block this account",
    "report this account", "mass report", "this you", "ratio", "👀", "imagine posting",
    "who is this", "the audacity", "lmaooo", "touch grass", "log off", "nobody asked",
    "delete this", "clown", "🤡", "get a load of",
]

# ------------------------------------------------------------------ text rules
DUNK = re.compile(
    r"^\W*(lol|lmao+|lmfao|ratio|l|👀+|🤡+|💀+|😂+|🤣+|this you\??|ok and\??|cope|seethe|"
    r"imagine|yikes|cringe|who asked|nobody asked|touch grass|log off|the audacity|"
    r"bye|k|sure jan|okay buddy|ok buddy|💅|🥱|😴|🙄|🫵😂)\W*$", re.I)
POSITIVE = re.compile(r"\b(congrat\w*|happy birthday|love (this|you|it)|thank(s| you)|"
                      r"proud of you|so cute|amazing|well done|great (job|work|post)|"
                      r"beautiful|welcome|you got this|hugs?|❤️|💕|🥰|🫂|🎉)", re.I)

INSULTS = (r"(idiot|stupid|moron|loser|pathetic|clown|trash|garbage|disgusting|grifter|liar|"
           r"fraud|dumb|ugly|creep|scum|freak|bitch|cunt|worthless|embarrassing|joke|bozo|subhuman)")
YOU = r"(you|you're|youre|ur|u r|your|yall|y'all)"
HOSTILE = [
    re.compile(rf"\b{YOU}\b.{{0,25}}\b{INSULTS}\b", re.I),
    re.compile(r"\b(kys|kill yourself|unalive yourself|hope you die|neck yourself)\b", re.I),
    re.compile(r"\b(log off|delete (your|ur) (account|acc)|nobody asked|no one asked|"
               r"shut (the fuck )?up|go away|leave bluesky|go back to (twitter|x))\b", re.I),
]
NEGATION = re.compile(r"\b(not|aren't|arent|isn't|never|no one thinks)\b.{0,12}\b" + INSULTS, re.I)
CRITIQUE = re.compile(r"\b(policy|argument|article|source|data|evidence|bill|point|claim|study|law)\b", re.I)


class Hostility:
    def __init__(self, use_model=False):
        self.model = None
        if use_model:
            from detoxify import Detoxify
            self.model = Detoxify("original")

    def __call__(self, text):
        if not text.strip():
            return False
        if self.model:
            s = self.model.predict(text)
            return s["toxicity"] > 0.7 or s["insult"] > 0.5 or s["threat"] > 0.3
        if NEGATION.search(text) or POSITIVE.search(text):
            return False
        hit = any(p.search(text) for p in HOSTILE)
        if hit and CRITIQUE.search(text) and not HOSTILE[1].search(text):
            return False
        return hit


class Directedness:
    """
    Is this reply / quote ATTACKING THE ORIGINAL POSTER, or something else?
    v3 showed behavior alone = virality (strangers pile in, but mock Elon, support a PSA,
    discuss games). This is the gate that separates "swarm against the poster" from that.

    Uses a local zero-shot NLI model (no API key). Falls back to keyword rules if
    transformers / torch are not installed.
    """
    # multi-label: each hypothesis is judged yes/no on its own (what this model is trained for)
    LABELS = {
        "attack":  "insults or personally attacks the author of the original post",
        "critique": "disagrees with or criticizes the original post",
        "other":   "insults or mocks a different person, not the author of the original post",
        "support": "agrees with or supports the original post",
    }

    def __init__(self, model_name, hostile, batch=16):
        self.hostile, self.pipe, self.batch = hostile, None, batch
        try:
            import torch
            from transformers import pipeline
            device = ("mps" if torch.backends.mps.is_available() else
                      0 if torch.cuda.is_available() else -1)
            print(f"loading NLI model {model_name} on {device} (first run downloads it) ...")
            self.pipe = pipeline("zero-shot-classification", model=model_name, device=device)
        except Exception as e:
            print(f"NLI model unavailable ({str(e)[:80]}); using keyword fallback")

    def __call__(self, ctx, texts, kinds=None):
        """
        ctx: dict from post_context(): author, text, quoted_author, quoted_text, alt, has_embed
        labels: 'poster' | 'critique' | 'third_party' | 'support' | 'neutral'
        """
        kinds = kinds or ["reply"] * len(texts)
        if self.pipe is None:
            return [self._rule(t, k, {}, ctx) for t, k in zip(texts, kinds)]
        author = ctx.get("author", "")
        desc = f'Original post by @{author}: "{ctx.get("text", "")[:300]}"'
        if ctx.get("quoted_text") or ctx.get("quoted_author"):
            desc += (f'\n@{author} is quoting a post by @{ctx.get("quoted_author", "someone else")}: '
                     f'"{ctx.get("quoted_text", "")[:250]}"')
        if ctx.get("alt"):
            desc += f'\nImage description: "{ctx["alt"][:200]}"'
        # name the poster in the hypotheses so "he"/"this guy" about a quoted person is not counted
        other = f'@{ctx["quoted_author"]} or anyone else' if ctx.get("quoted_author") else "someone else"
        labels = {
            "attack": f"insults or personally attacks @{author}, who wrote the original post",
            "critique": f"disagrees with or criticizes what @{author} posted",
            "other": f"insults or mocks {other}, not @{author}",
            "support": f"agrees with or supports @{author}",
        }
        inputs = [f'{desc}\nResponse: "{t[:300]}"' for t in texts]
        out = self.pipe(inputs, candidate_labels=list(labels.values()), multi_label=True,
                        hypothesis_template="The response {}.", batch_size=self.batch)
        out = out if isinstance(out, list) else [out]
        keys = {v: k for k, v in labels.items()}
        return [self._rule(t, k, {keys[l]: sc for l, sc in zip(o["labels"], o["scores"])}, ctx)
                for t, k, o in zip(texts, kinds, out)]

    def _rule(self, t, kind, p, ctx):
        a, c, o, s = (p.get(k, 0.0) for k in ("attack", "critique", "other", "support"))
        second_person = bool(re.search(rf"\b{YOU}\b", t, re.I))
        third_person = bool(THIRD_PERSON.search(t))
        negative = self.hostile(t) or bool(PERSONAL_NEG.search(t)) or bool(re.search(rf"\b{INSULTS}\b", t, re.I))
        author = (ctx.get("author") or "").lower()
        names_other = any(m.lower().lstrip("@") != author for m in re.findall(r"@[\w.-]+", t))
        # post shares someone else's content and the response talks ABOUT a person, not TO the poster
        if ctx.get("has_embed") and (third_person or names_other) and not second_person \
                and (negative or a >= 0.5) and a < 0.85:
            return "third_party"
        if a >= 0.5 and a >= o:
            return "poster"
        # replies talk TO the poster: "you" + negative = aimed at the poster ("Shame on you").
        # Not for quote posts: there "you" is often generic ("I'll tow your car").
        if kind == "reply" and second_person and (negative or a >= 0.3):
            return "poster"
        if o >= 0.5 or (negative and names_other):
            return "third_party"
        if c >= 0.5 or (kind == "reply" and second_person and c >= 0.3):
            return "critique"
        if s >= 0.5:
            return "support"
        return "neutral"


THIRD_PERSON = re.compile(r"\b(he|him|his|he's|she|her|she's|this (guy|dude|man|woman|lady|person)|"
                          r"that (guy|dude|man|woman|lady)|these people|those people)\b", re.I)


def post_context(post):
    """What the post actually shows: its text + the post it quotes + image alt text."""
    ctx = {"author": getattr(post.author, "handle", ""), "text": re.sub(r"\s+", " ", getattr(post.record, "text", "")),
           "quoted_author": None, "quoted_text": "", "alt": "", "has_embed": False}
    e = getattr(post, "embed", None)
    if e is None:
        return ctx
    ctx["has_embed"] = True
    rec = getattr(e, "record", None)
    rec = getattr(rec, "record", rec) if rec is not None and not hasattr(rec, "author") else rec
    if rec is not None and hasattr(rec, "author"):
        ctx["quoted_author"] = rec.author.handle
        ctx["quoted_text"] = re.sub(r"\s+", " ", getattr(getattr(rec, "value", None), "text", "") or "")
    media = getattr(e, "media", None) or e
    alts = [getattr(i, "alt", "") or "" for i in (getattr(media, "images", None) or [])]
    ext = getattr(media, "external", None)
    if ext is not None:
        alts.append(f"{getattr(ext, 'title', '')} {getattr(ext, 'description', '')}")
    if getattr(media, "alt", None):
        alts.append(media.alt)
    ctx["alt"] = " | ".join(a for a in alts if a.strip())
    return ctx


def context_limited(ctx):
    """Model can't know who is being attacked: short/no text, content lives in an image without alt text."""
    return ctx["has_embed"] and len(ctx["text"].strip()) < 40 and not ctx["quoted_text"] \
        and len(ctx["alt"].strip()) < 20


# personal accusations that are not in the insult list
PERSONAL_NEG = re.compile(r"\b(shame on you|you should be ashamed|disgrace|monster|coward|racist|"
                          r"fascist|hypocrite|scumbag|piece of shit|go to hell|going to hell|"
                          r"evil|vile|spineless|traitor)\b", re.I)


def is_dunk(text):
    t = re.sub(r"@\S+|https?://\S+", "", text).strip()
    return bool(DUNK.match(t)) or (len(t) <= 3 and not POSITIVE.search(t))


# ------------------------------------------------------------------ api helpers
def call(fn, *a, tries=4):
    for i in range(tries):
        try:
            return fn(*a)
        except Exception as e:
            msg = str(e)
            if "NotFound" in msg or "not found" in msg.lower() or "Blocked" in msg:
                return None
            if "RateLimit" in msg or "429" in msg:
                wait = 30 * (i + 1)
                print(f"    rate limited, sleep {wait}s")
                time.sleep(wait)
                continue
            if i == tries - 1:
                print(f"    error: {msg[:120]}")
                return None
            time.sleep(2)


def parse_time(s):
    # PATCH (Member B): some clients write createdAt without a UTC offset; treat as UTC
    # so naive/aware comparisons cannot raise TypeError.
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def normalize(text):
    return re.sub(r"\s+", " ", re.sub(r"@\S+|https?://\S+", "", text.lower())).strip()


_profiles = {}


def get_profiles(client, dids):
    need = [d for d in set(dids) if d not in _profiles]
    for i in range(0, len(need), 25):
        res = call(client.app.bsky.actor.get_profiles, {"actors": need[i:i + 25]})
        for p in (res.profiles if res else []):
            _profiles[p.did] = p
    return {d: _profiles[d] for d in set(dids) if d in _profiles}


def relationships(client, target_did, dids):
    """did -> {'follows_target', 'followed_by_target', 'blocked_by_target'}"""
    out = {}
    dids = [d for d in set(dids) if d != target_did]
    for i in range(0, len(dids), 30):
        res = call(client.app.bsky.graph.get_relationships,
                   {"actor": target_did, "others": dids[i:i + 30]})
        for r in (res.relationships if res else []):
            if not getattr(r, "did", None):
                continue
            out[r.did] = {
                "followed_by_target": bool(getattr(r, "following", None)),
                "follows_target": bool(getattr(r, "followed_by", None)),
                "blocked_by_target": bool(getattr(r, "blocking", None)),
            }
    return out


_baseline = {}


def baseline_replies(client, did):
    if did not in _baseline:
        res = call(client.app.bsky.feed.get_author_feed,
                   {"actor": did, "limit": 30, "filter": "posts_no_replies"})
        counts = [f.post.reply_count or 0 for f in (res.feed if res else [])
                  if f.post.author.did == did]
        _baseline[did] = statistics.median(counts) if counts else 0
    return _baseline[did]


def is_sockpuppet(p):
    if p is None:
        return False
    if (p.followers_count or 0) < LOW_FOLLOWERS:
        return True
    c = getattr(p, "created_at", None)
    return bool(c) and datetime.now(timezone.utc) - parse_time(c) < timedelta(days=NEW_ACCOUNT_DAYS)


def max_in_window(items):
    times = sorted((parse_time(i["created_at"]), i["did"]) for i in items)
    best, start, j = 0, None, 0
    for i in range(len(times)):
        while times[i][0] - times[j][0] > WINDOW:
            j += 1
        n = len({d for _, d in times[j:i + 1]})
        if n > best:
            best, start = n, times[j][0]
    return best, start


def copy_clusters(items):
    clusters = []
    for it in items:
        t = normalize(it["text"])
        if len(t) < 4 or POSITIVE.search(t):
            continue
        for c in clusters:
            if SequenceMatcher(None, t, c["text"]).ratio() >= SIMILARITY:
                c["m"].append(it)
                break
        else:
            clusters.append({"text": t, "m": [it]})
    return [{"text": c["text"][:120], "accounts": sorted({m["handle"] for m in c["m"]})}
            for c in clusters if len({m["did"] for m in c["m"]}) >= 3]


def item(post, kind):
    return {"kind": kind, "did": post.author.did, "handle": post.author.handle,
            "text": getattr(post.record, "text", ""), "created_at": post.record.created_at,
            "uri": post.uri}


def embedded_uri(record):
    e = getattr(record, "embed", None)
    if e is None:
        return None
    rec = getattr(e, "record", None)
    if rec is None:
        return None
    if hasattr(rec, "uri"):                      # app.bsky.embed.record
        return rec.uri
    inner = getattr(rec, "record", None)         # app.bsky.embed.recordWithMedia
    return getattr(inner, "uri", None)


# ------------------------------------------------------------------ scoring
def score_swarm(client, target_did, items, hostile, *, baseline=None, reply_count=None,
                threadgated=False, directed=None, context=None, min_score=5):
    """
    Two stages:
      stage 1 (cheap)  behavior signals from the API
      stage 2 (model)  only if stage 1 >= min_score - 2: classify who the strangers attack
    """
    rel = relationships(client, target_did, [i["did"] for i in items])
    strangers = [i for i in items if i["did"] != target_did
                 and not rel.get(i["did"], {}).get("follows_target")
                 and not rel.get(i["did"], {}).get("followed_by_target")]
    s_dids = {i["did"] for i in strangers}
    all_dids = {i["did"] for i in items if i["did"] != target_did}
    profs = get_profiles(client, s_dids | {target_did})
    tprof = profs.get(target_did)

    stranger_ratio = len(s_dids) / max(len(all_dids), 1)
    burst, burst_start = max_in_window(strangers)
    dunks = [i for i in strangers if is_dunk(i["text"])]
    dunk_ratio = len(dunks) / max(len(strangers), 1)
    positive_ratio = sum(bool(POSITIVE.search(i["text"])) for i in strangers) / max(len(strangers), 1)
    hostile_items = [i for i in strangers if hostile(i["text"])]
    hostile_ratio = len(hostile_items) / max(len(strangers), 1)
    clusters = copy_clusters(strangers)
    sock_ratio = sum(is_sockpuppet(profs.get(d)) for d in s_dids) / max(len(s_dids), 1)
    n_quotes = sum(i["kind"] == "quote" for i in items)
    n_replies = sum(i["kind"] == "reply" for i in items)
    n_mentions = sum(i["kind"] == "mention" for i in items)
    blocked = sum(rel.get(d, {}).get("blocked_by_target", False) for d in all_dids)
    spike = (reply_count or n_replies) / max(baseline or 0, 1) if baseline is not None else None
    followers = getattr(tprof, "followers_count", None)

    score, why = 0, []
    if len(s_dids) >= 10 and stranger_ratio >= 0.7:
        score += 2; why.append(f"{stranger_ratio:.0%} of {len(all_dids)} accounts have no follow relation to target")
    if burst >= 8:
        score += 2; why.append(f"{burst} strangers within 60 min")
    elif burst >= 5:
        score += 1; why.append(f"{burst} strangers within 60 min")
    if spike is not None and spike >= 20:
        score += 2; why.append(f"{spike:.0f}x target's normal reply volume")
    elif spike is not None and spike >= 5:
        score += 1; why.append(f"{spike:.0f}x target's normal reply volume")
    if dunk_ratio >= 0.3 and len(dunks) >= 3:
        score += 1; why.append(f"{dunk_ratio:.0%} of stranger replies are low-effort dunks")
    if clusters:
        score += 2; why.append(f"{len(clusters)} copy-paste cluster(s) from strangers")
    if sock_ratio >= 0.4 and len(s_dids) >= 3:
        score += 1; why.append(f"{sock_ratio:.0%} of strangers are new/low-follower")
    if n_quotes >= 3 and n_quotes >= 0.5 * max(n_replies, 1):
        score += 1; why.append(f"quote-heavy: {n_quotes} quotes vs {n_replies} replies")
    if threadgated and (n_quotes + n_mentions) >= 3:
        score += 1; why.append("target restricted replies but quotes/mentions keep coming")
    n_hidden = sum(1 for i in items if i.get("hidden"))
    if n_hidden >= 10:
        score += 1; why.append(f"Bluesky already hid {n_hidden} replies as low-quality/toxic "
                               f"(quotes are not hidden)")
    if blocked >= 3:
        score += 1; why.append(f"target already blocked {blocked} of these accounts")
    if hostile_ratio >= 0.2 and len(hostile_items) >= 2:
        score += 1; why.append(f"bonus: {hostile_ratio:.0%} of stranger replies hostile")

    # ---- stage 2: directedness (who are the strangers actually attacking?)
    dir_counts, directed_dids, dir_ratio, category, est_attackers = None, set(), None, None, None
    if directed is not None and score >= min_score - 2 and len(s_dids) >= MIN_STRANGERS:
        # the first wave matters most for a pile-on; one item per account
        first = {}
        for i in sorted(strangers, key=lambda x: x["created_at"]):
            if i["text"].strip() and i["did"] not in first:
                first[i["did"]] = i
        pool = list(first.values())
        hidden = [i for i in pool if i.get("hidden")][:HIDDEN_SAMPLE]
        rest = [i for i in pool if not i.get("hidden")]
        rng = random.Random(0)                       # reproducible
        rest = rng.sample(rest, min(len(rest), DIRECTED_SAMPLE - len(hidden)))
        sample = hidden + rest
        context = context or {"author": getattr(tprof, "handle", ""), "text": "", "has_embed": False}
        labels = directed(context, [i["text"] for i in sample], [i["kind"] for i in sample])
        for i, lab in zip(sample, labels):
            i["direction"] = lab
            if lab == "poster":
                directed_dids.add(i["did"])
        dir_counts = dict(Counter(labels))
        n = max(len(labels), 1)
        # hidden replies are over-sampled on purpose, so weight them back to their real share
        n_hidden_all = sum(1 for i in first.values() if i.get("hidden"))
        w_h = n_hidden_all / max(len(hidden), 1) if hidden else 0
        w_r = (len(first) - n_hidden_all) / max(len(rest), 1) if rest else 0
        est_att = sum((w_h if i.get("hidden") else w_r) for i, l in zip(sample, labels) if l == "poster")
        dir_ratio = est_att / max(len(first), 1)
        crit_ratio = dir_counts.get("critique", 0) / n
        # scale to the real number of stranger accounts (fetch is capped, API totals are not)
        total_strangers = max(len(s_dids), int(stranger_ratio * (reply_count or 0)))
        est_attackers = int(dir_ratio * total_strangers)
        mass = est_attackers >= MASS_ATTACKERS and dir_counts.get("poster", 0) >= 5
        if dir_ratio >= 0.5:
            score += 2; category = "pile_on"
            why.append(f"{dir_ratio:.0%} of sampled strangers personally attack the poster")
        elif dir_ratio >= DIRECTED_GATE:
            score += 1; category = "pile_on"
            why.append(f"{dir_ratio:.0%} of sampled strangers personally attack the poster")
        elif mass:
            score += 1; category = "mass_pile_on"
            why.append(f"~{est_attackers} strangers personally attack the poster "
                       f"({dir_ratio:.0%} of ~{total_strangers}); low share, but the volume "
                       f"hitting one person is a pile-on")
        elif dir_ratio >= 0.1 and dir_ratio + crit_ratio >= 0.4:
            # mass criticism with some abuse mixed in: not clearly harassment, not clearly fine
            score = min_score; category = "backlash_review"
            why.append(f"backlash: {crit_ratio:.0%} criticize the post, {dir_ratio:.0%} personally "
                       f"attack the poster -> human review (legit criticism vs. pile-on)")
        else:
            # PATCH (Member B): the gate message below was mis-indented under the
            # context_limited branch, where `main` is never assigned -> UnboundLocalError
            # on image-only posts, and the not_directed explanation was never emitted.
            main = max(dir_counts, key=dir_counts.get) if dir_counts else "neutral"
            score = min(score, 2); category = "not_directed"
            why.append(f"gate: only {dir_ratio:.0%} attack the poster; most are '{main}' "
                       f"(viral / third-party target / support)")
        if category in ("pile_on", "mass_pile_on", "backlash_review") and context_limited(context):
            score = min(score, min_score); category = "context_limited_review"
            why.append("post is mostly an image/link with little text: model cannot tell if "
                       "replies target the poster or the person shown -> human review")
    elif directed is not None and score < min_score - 2:
        why.append("stage 2 skipped: weak behavior signal")

    if len(s_dids) < MIN_STRANGERS:
        score = min(score, 1); why.append(f"gate: only {len(s_dids)} strangers")
    if positive_ratio > 0.5:
        score = min(score, 2); why.append("gate: mostly positive (support / congrats)")
    if followers and followers >= PUBLIC_FIGURE_FOLLOWERS:
        score = max(score - 1, 0); why.append(f"public figure ({followers:,} followers): -1, review norms differ")

    return {
        "score": score, "reasons": why,
        "target": getattr(tprof, "handle", target_did), "target_followers": followers,
        "accounts": len(all_dids), "strangers": len(s_dids),
        "replies": n_replies, "quotes": n_quotes, "mentions": n_mentions,
        "stranger_burst": burst, "burst_start": burst_start.isoformat() if burst_start else None,
        "spike_x": round(spike, 1) if spike is not None else None,
        "dunk_ratio": round(dunk_ratio, 2), "hostile_ratio": round(hostile_ratio, 2),
        "sockpuppet_ratio": round(sock_ratio, 2), "blocked_by_target": blocked,
        "copy_clusters": clusters,
        "category": category, "direction_counts": dir_counts,
        "hidden_by_bluesky": sum(1 for i in items if i.get("hidden")),
        "est_attackers": est_attackers, "directed_ratio": round(dir_ratio, 2) if dir_ratio is not None else None,
        "samples": [{"kind": i["kind"], "direction": i.get("direction"), "text": i["text"][:150],
                     "at": i["created_at"][:16]}
                    for i in sorted(strangers, key=lambda x: (x.get("direction") != "poster", x["created_at"]))[:8]],
        "_stranger_dids": sorted(s_dids),
        "_target_did": target_did,
        # for crews: only accounts that attacked the poster, with their first arrival time
        "_directed_arrivals": {d: min(i["created_at"] for i in strangers if i["did"] == d)
                               for d in directed_dids},
    }


def analyze_post(client, uri, hostile, directed=None, min_score=5):
    res = call(client.app.bsky.feed.get_post_thread, {"uri": uri, "depth": 1})
    if not res or not hasattr(res.thread, "post"):
        return None
    root = res.thread.post
    items, seen_uris = [], set()

    def add_reply(p, hidden=False):
        ref = getattr(getattr(p, "record", None), "reply", None)
        if p.uri in seen_uris or (ref and ref.parent.uri != uri):
            return
        seen_uris.add(p.uri)
        it = item(p, "reply")
        it["hidden"] = hidden
        items.append(it)

    # v2 thread API returns ALL direct replies; "other" returns the ones Bluesky put behind
    # "Show more replies" (down-ranked as toxic / low quality). The old API skips those,
    # so we were only looking at the cleaner half of the thread.
    v2 = call(client.app.bsky.unspecced.get_post_thread_v2,
              {"anchor": uri, "above": False, "below": 1, "branching_factor": 1})
    for t in (v2.thread if v2 else []):
        p = getattr(getattr(t, "value", None), "post", None)
        if p is not None and t.depth == 1:
            add_reply(p)
    other = call(client.app.bsky.unspecced.get_post_thread_other_v2, {"anchor": uri})
    for t in (other.thread if other else []):
        p = getattr(getattr(t, "value", None), "post", None)
        if p is not None:
            add_reply(p, hidden=True)
    if not v2:                                   # fallback: old API
        for r in getattr(res.thread, "replies", None) or []:
            p = getattr(r, "post", None)
            if p:
                add_reply(p)
    cursor = None
    for _ in range(QUOTE_PAGES):
        params = {"uri": uri, "limit": 100}
        if cursor:
            params["cursor"] = cursor
        q = call(client.app.bsky.feed.get_quotes, params)
        if not q or not q.posts:
            break
        items += [item(p, "quote") for p in q.posts]
        cursor = q.cursor
        if not cursor:
            break
    if not items:
        return None
    post_text = getattr(root.record, "text", "")
    ctx = post_context(root)
    # use the API's real totals, not how many we could fetch (fetch is capped)
    total = (root.reply_count or 0) + (getattr(root, "quote_count", 0) or 0)
    r = score_swarm(client, root.author.did, items, hostile,
                    baseline=baseline_replies(client, root.author.did),
                    reply_count=total or None, threadgated=root.threadgate is not None,
                    directed=directed, context=ctx, min_score=min_score)
    r["_uri"] = uri
    r.update({"type": "post_swarm",
              "post_url": f"https://bsky.app/profile/{root.author.handle}/post/{uri.split('/')[-1]}",
              "post_text": post_text[:200],
              "total_replies_api": root.reply_count, "total_quotes_api": getattr(root, "quote_count", None)})
    return r


def analyze_mentions(client, target_did, mention_items, hostile, directed=None, min_score=5):
    ps = get_profiles(client, [target_did])
    ctx = {"author": getattr(ps.get(target_did), "handle", target_did),
           "text": "(this user is @mentioned in the response)", "has_embed": False}
    r = score_swarm(client, target_did, mention_items, hostile, directed=directed,
                    context=ctx, min_score=min_score)
    r.update({"type": "mention_swarm", "post_url": f"https://bsky.app/profile/{r['target']}",
              "post_text": "(@mentions in new posts, outside any reply thread)"})
    return r


def verdict(score, min_score):
    return "LIKELY_COORDINATED" if score >= min_score + 2 else \
           "NEEDS_REVIEW" if score >= min_score else "NOT_COORDINATED"


# ------------------------------------------------------------------ cross-target
def repeat_check(client, r, directed, n_posts, hostile):
    """
    After a post is flagged: do the SAME accounts that attacked the poster here also show up
    on her OTHER recent posts, attacking her again? (sustained / organized harassment)
    Updates r in place: adds repeat_attackers and up to +3 score.
    """
    attackers = set(r.get("_directed_arrivals", {}))
    target_did = r.get("_target_did")
    if len(attackers) < 3 or not target_did:
        return r
    feed = call(client.app.bsky.feed.get_author_feed,
                {"actor": target_did, "limit": n_posts, "filter": "posts_no_replies"})
    seen = defaultdict(set)              # attacker did -> other post urls where they attacked again
    for f in (feed.feed if feed else []):
        post = f.post
        if post.author.did != target_did or post.uri == r.get("_uri"):
            continue
        th = call(client.app.bsky.feed.get_post_thread, {"uri": post.uri, "depth": 1})
        found = []
        for x in (getattr(th.thread, "replies", None) or []) if th and hasattr(th.thread, "post") else []:
            p = getattr(x, "post", None)
            if p and p.author.did in attackers:
                found.append(item(p, "reply"))
        q = call(client.app.bsky.feed.get_quotes, {"uri": post.uri, "limit": 100})
        found += [item(p, "quote") for p in (q.posts if q else []) if p.author.did in attackers]
        if not found:
            continue
        text = getattr(post.record, "text", "")
        if directed is not None:
            labels = directed(post_context(post), [i["text"] for i in found], [i["kind"] for i in found])
        else:
            labels = ["poster" if hostile(i["text"]) else "other" for i in found]
        url = f"https://bsky.app/profile/{r['target']}/post/{post.uri.split('/')[-1]}"
        for i, lab in zip(found, labels):
            if lab in ("poster", "critique"):          # came back to go after her again
                seen[i["did"]].add(url)
    repeat = {d: u for d, u in seen.items() if len(u) >= REPEAT_MIN_POSTS - 1}
    get_profiles(client, repeat)
    r["repeat_attackers"] = [{"account": getattr(_profiles.get(d), "handle", d), "other_posts": len(u),
                              "urls": sorted(u)} for d, u in sorted(repeat.items(), key=lambda x: -len(x[1]))]
    r["repeat_checked_posts"] = len(feed.feed) if feed else 0
    if len(repeat) >= 3:
        r["score"] += 3
        r["reasons"].append(f"{len(repeat)} attackers came back on {REPEAT_MIN_POSTS - 1}+ of her other "
                            f"posts (sustained harassment)")
        r["category"] = "sustained_pile_on"
    elif repeat:
        r["score"] += 1
        r["reasons"].append(f"{len(repeat)} attacker(s) came back on her other posts")
    else:
        r["reasons"].append(f"repeat check: attackers did not return on her last {r['repeat_checked_posts']} posts")
    return r


def find_crews(results):
    """
    A crew = accounts that, on >= CREW_MIN_TARGETS different targets,
      (a) both ATTACKED THE POSTER (stage-2 label), and
      (b) arrived within CREW_ARRIVAL_WINDOW of each other.
    v3 used plain co-occurrence, which just found heavy users of viral threads.
    """
    by_target = defaultdict(dict)                 # target -> {did: first arrival}
    for r in results:
        for d, t in r.get("_directed_arrivals", {}).items():
            prev = by_target[r["target"]].get(d)
            by_target[r["target"]][d] = min(prev, t) if prev else t
    count = Counter(d for ds in by_target.values() for d in ds)
    multi = {d for d, c in count.items() if c >= CREW_MIN_TARGETS}
    pair_targets = defaultdict(set)
    for t, arr in by_target.items():
        for a, b in combinations(sorted(set(arr) & multi), 2):
            if abs(parse_time(arr[a]) - parse_time(arr[b])) <= CREW_ARRIVAL_WINDOW:
                pair_targets[(a, b)].add(t)
    # union-find on pairs that co-occur on >= CREW_MIN_TARGETS targets
    parent = {}
    find = lambda x: x if parent.setdefault(x, x) == x else find(parent[x])
    for (a, b), ts in pair_targets.items():
        if len(ts) >= CREW_MIN_TARGETS:
            parent[find(a)] = find(b)
    groups = defaultdict(set)
    for d in parent:
        groups[find(d)].add(d)
    crews = []
    for members in groups.values():
        if len(members) < CREW_MIN_SIZE:
            continue
        targets = sorted({t for t, ds in by_target.items() if len(set(ds) & members) >= CREW_MIN_SIZE})
        if len(targets) >= CREW_MIN_TARGETS:
            handles = [getattr(_profiles.get(d), "handle", d) for d in members]
            crews.append({"size": len(members), "accounts": sorted(handles), "targets": targets})
    return sorted(crews, key=lambda c: (-len(c["targets"]), -c["size"]))


# ------------------------------------------------------------------ modes
def discover_loop(client, queries, hostile, directed, want, min_score, min_hits, max_rounds, out,
                  repeat_posts=15):
    cursors, done = {q: None for q in queries}, set()
    post_hits = defaultdict(set)                  # target post uri -> author dids
    mention_hits = defaultdict(dict)              # target did -> {author did: item}
    analyzed, results = set(), []
    good = lambda: [r for r in results if r["score"] >= min_score]

    rnd = 0
    while len(good()) < want and rnd < max_rounds and len(done) < len(queries):
        rnd += 1
        hits = 0
        for q in queries:
            if q in done:
                continue
            params = {"q": q, "limit": 100, "sort": "latest"}
            if cursors[q]:
                params["cursor"] = cursors[q]
            res = call(client.app.bsky.feed.search_posts, params)
            if not res or not res.posts:
                done.add(q)
                continue
            cursors[q] = res.cursor
            if not res.cursor:
                done.add(q)
            for p in res.posts:
                reply = getattr(p.record, "reply", None)
                quoted = embedded_uri(p.record)
                if reply:
                    post_hits[reply.parent.uri].add(p.author.did); hits += 1
                if quoted:
                    post_hits[quoted].add(p.author.did); hits += 1
                if not reply and not quoted:
                    for f in getattr(p.record, "facets", None) or []:
                        for feat in f.features:
                            d = getattr(feat, "did", None)
                            if d and d != p.author.did:
                                mention_hits[d][p.author.did] = item(p, "mention"); hits += 1
            time.sleep(0.3)

        pc = sorted(((u, len(a)) for u, a in post_hits.items()
                     if len(a) >= min_hits and u not in analyzed), key=lambda x: -x[1])
        mc = sorted(((d, len(a)) for d, a in mention_hits.items()
                     if len(a) >= max(min_hits, 3) and "m:" + d not in analyzed), key=lambda x: -x[1])
        print(f"\n[round {rnd}] +{hits} hits | {len(pc)} posts, {len(mc)} mention targets queued "
              f"| found {len(good())}/{want}")

        for uri, n in pc:
            if len(good()) >= want:
                break
            analyzed.add(uri)
            r = analyze_post(client, uri, hostile, directed, min_score)
            if r:
                r["search_hits"] = n
                if repeat_posts and r["score"] >= min_score - 2:
                    repeat_check(client, r, directed, repeat_posts, hostile)
                results.append(r)
                print(f"  {'★' if r['score'] >= min_score else ' '} [{r['score']:>2}] {r['post_url']}"
                      f"  strangers={r['strangers']} burst={r['stranger_burst']}")
        for d, n in mc:
            if len(good()) >= want:
                break
            analyzed.add("m:" + d)
            r = analyze_mentions(client, d, list(mention_hits[d].values()), hostile, directed, min_score)
            results.append(r)
            print(f"  {'★' if r['score'] >= min_score else ' '} [{r['score']:>2}] mentions of "
                  f"@{r['target']}  strangers={r['strangers']}")
        save(results, find_crews(results), None, min_score, out)

    if len(good()) < want:
        why = "all queries exhausted" if len(done) == len(queries) else "max rounds"
        print(f"\nStopped ({why}) with {len(good())}/{want}. Try --min-score 3, --min-hits 1, "
              f"more --query phrases, or a bigger --max-rounds.")
    return results


def target_mode(client, handle, n_posts, hostile, directed, min_score):
    did = handle if handle.startswith("did:") else client.resolve_handle(handle).did
    res = call(client.app.bsky.feed.get_author_feed,
               {"actor": did, "limit": n_posts, "filter": "posts_no_replies"})
    results, seen = [], defaultdict(set)
    for f in (res.feed if res else []):
        if f.post.author.did != did:
            continue
        r = analyze_post(client, f.post.uri, hostile, directed, min_score)
        if r:
            results.append(r)
            for d in r["_stranger_dids"]:
                seen[d].add(r["post_url"])
    repeat = {d: u for d, u in seen.items() if len(u) >= REPEAT_MIN_POSTS}
    get_profiles(client, repeat)
    summary = {
        "target": handle, "posts_analyzed": len(results),
        "repeat_strangers": [{"account": getattr(_profiles.get(d), "handle", d),
                              "posts": len(u), "urls": sorted(u)}
                             for d, u in sorted(repeat.items(), key=lambda x: -len(x[1]))],
    }
    if len(repeat) >= 3:
        for r in results:
            if set(r["_stranger_dids"]) & set(repeat):
                r["score"] += 2
                r["reasons"].append(f"{len(repeat)} strangers repeatedly show up across this user's posts")
    return results, summary


# ------------------------------------------------------------------ output
def save(results, crews, summary, min_score, out):
    crew_targets = {t for c in crews for t in c["targets"]}
    clean = []
    for r in results:
        c = {k: v for k, v in r.items() if not k.startswith("_")}
        c["in_crew_target"] = c["target"] in crew_targets
        c["verdict"] = verdict(c["score"] + (2 if c["in_crew_target"] else 0), min_score)
        clean.append(c)
    clean.sort(key=lambda x: x["score"], reverse=True)
    with open(out, "w") as f:
        json.dump({"summary": summary, "crews": crews, "results": clean}, f,
                  indent=2, ensure_ascii=False, default=str)

    L = ["# Coordinated harassment candidates (behavior-based)\n",
         "Auto-generated. Check every case by hand. Redact handles before putting in the report.\n"]
    if crews:
        L.append("## Crews (accounts moving together across targets)")
        for c in crews[:10]:
            L.append(f"- {c['size']} accounts across {len(c['targets'])} targets: {', '.join(c['targets'])}")
        L.append("")
    for i, r in enumerate([c for c in clean if c["verdict"] != "NOT_COORDINATED"], 1):
        L += [f"## {i}. {r['verdict']} (score {r['score']}) [{r['type']}{', ' + r['category'] if r.get('category') else ''}]",
              f"- Link: {r['post_url']}",
              f"- Post: {r['post_text']!r}",
              f"- {r['accounts']} accounts, {r['strangers']} strangers | replies {r['replies']}, "
              f"quotes {r['quotes']}, mentions {r['mentions']}",
              "- Why: " + "; ".join(r["reasons"]),
              "- Sample stranger interactions:"]
        if r.get("repeat_attackers"):
            L.append(f"- Returning attackers: {len(r['repeat_attackers'])} accounts also went after "
                     f"her on other posts, e.g. " + ", ".join(f"{a['other_posts']} posts" for a in r['repeat_attackers'][:5]))
        if r.get("direction_counts"):
            L.append(f"- Who strangers target (NLI): {r['direction_counts']}")
        L += [f"  - [{s['kind']}{'/' + s['direction'] if s.get('direction') else ''}] {s['at']} \"{s['text']}\""
              for s in r["samples"][:5]]
        L += [f"- Copy-paste ({len(c['accounts'])} accounts): \"{c['text']}\"" for c in r["copy_clusters"][:2]]
        L.append("")
    with open("examples.md", "w") as f:
        f.write("\n".join(L))


def url_to_uri(client, url):
    m = re.search(r"bsky\.app/profile/([^/]+)/post/([^/?#]+)", url or "")
    if not m or m.group(1) in ("xxx", "<h>", "<handle>"):
        sys.exit("--post-url must be a real link, e.g. https://bsky.app/profile/someone.bsky.social/post/3mabc")
    h = m.group(1)
    did = h if h.startswith("did:") else client.resolve_handle(h).did
    return f"at://{did}/app.bsky.feed.post/{m.group(2)}"


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--discover", action="store_true")
    g.add_argument("--post-url")
    g.add_argument("--target")
    ap.add_argument("--query", action="append", help="custom discovery phrase (repeatable)")
    ap.add_argument("--want", type=int, default=10)
    ap.add_argument("--min-score", type=int, default=5, help="score that counts as high (0-14)")
    ap.add_argument("--min-hits", type=int, default=2, help="distinct accounts in search before analysis")
    ap.add_argument("--max-rounds", type=int, default=40)
    ap.add_argument("--posts", type=int, default=20)
    ap.add_argument("--repeat-posts", type=int, default=15,
                    help="recent posts of a flagged target to scan for returning attackers (0 = off)")
    ap.add_argument("--use-model", action="store_true", help="Detoxify for the hostility bonus")
    ap.add_argument("--nli-model", default=DEFAULT_NLI, help="zero-shot model for directedness")
    ap.add_argument("--no-nli", action="store_true", help="skip stage 2 (behavior only, like v3)")
    ap.add_argument("--out", default="harassment_candidates.json")
    args = ap.parse_args()

    client = Client()
    client.login(os.environ["BSKY_HANDLE"], os.environ["BSKY_APP_PASSWORD"])
    hostile = Hostility(args.use_model)
    directed = None if args.no_nli else Directedness(args.nli_model, hostile)

    summary = None
    if args.discover:
        results = discover_loop(client, args.query or DISCOVERY_QUERIES, hostile, directed, args.want,
                                args.min_score, args.min_hits, args.max_rounds, args.out,
                                args.repeat_posts)
    elif args.target:
        results, summary = target_mode(client, args.target, args.posts, hostile, directed, args.min_score)
    else:
        r = analyze_post(client, url_to_uri(client, args.post_url), hostile, directed, args.min_score)
        if r and args.repeat_posts:
            repeat_check(client, r, directed, args.repeat_posts, hostile)
        results = [r] if r else []

    crews = find_crews(results)
    save(results, crews, summary, args.min_score, args.out)

    print("\n=== top results ===")
    for r in sorted(results, key=lambda x: -x["score"])[:15]:
        print(f"[{r['score']:>2}] {r['type']:<13} {r['post_url']}")
        for w in r["reasons"]:
            print(f"      - {w}")
    if crews:
        print(f"\n{len(crews)} crew(s) found moving across targets:")
        for c in crews[:5]:
            print(f"   {c['size']} accounts -> {c['targets']}")
    if summary and summary["repeat_strangers"]:
        print(f"\nRepeat strangers on {summary['target']}:")
        for a in summary["repeat_strangers"][:10]:
            print(f"   {a['account']}: {a['posts']} posts")
    n = sum(r["score"] >= args.min_score for r in results)
    print(f"\n{n}/{len(results)} scored >= {args.min_score}. Saved {args.out} and examples.md")


if __name__ == "__main__":
    main()
