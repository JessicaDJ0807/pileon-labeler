"""Synthetic threads written as gateway fixtures. Handles end in ".synthetic"."""

from datetime import datetime, timedelta, timezone

from pileon import config
from pileon.bsky_api import BlueskyGateway

BASE_TIME = datetime(2026, 11, 3, 7, 0, tzinfo=timezone.utc)


def did_of(handle):
    return "did:plc:" + handle.split(".")[0].replace("-", "")


def make_post(handle, rkey, text, minutes=0.0, parent_uri=None, quoted_uri=None,
              reply_count=0, quote_count=0, context=None):
    did = did_of(handle)
    uri = f"at://{did}/app.bsky.feed.post/{rkey}"
    ctx = {"author": handle, "text": text, "quoted_author": None, "quoted_text": "", "alt": "",
           "has_embed": False}
    ctx.update(context or {})
    return {
        "uri": uri, "cid": "bafy" + rkey, "url": f"https://bsky.app/profile/{handle}/post/{rkey}",
        "author_did": did, "author_handle": handle, "text": text,
        "created_at": (BASE_TIME + timedelta(minutes=minutes)).isoformat(),
        "reply_parent_uri": parent_uri, "reply_root_uri": parent_uri, "quoted_uri": quoted_uri,
        "reply_count": reply_count, "quote_count": quote_count, "threadgated": False, "context": ctx,
    }


class Scenario:
    """A target post and the replies/quotes around it."""

    def __init__(self, name, post_text, *, bio="", followers=500, context=None, baseline=1):
        self.name = name
        self.handle = f"{name.replace('_', '-')}.synthetic"
        self.post_text = post_text
        self.bio, self.followers, self.context, self.baseline = bio, followers, context, baseline
        self.replies = []          # (post dict, is_stranger, hidden)
        self.history = []          # [{"post":..., "interactions": [...]}]
        self._n = 0

    @property
    def target(self):
        n_replies = sum(1 for p, _, _ in self.replies if p["reply_parent_uri"])
        n_quotes = len(self.replies) - n_replies
        post = make_post(self.handle, "target", self.post_text, reply_count=n_replies,
                         quote_count=n_quotes, context=self.context)
        return post

    def add(self, texts, *, stranger=True, kind="reply", hidden=False, prefix="s", spacing=0.5):
        """Add one interaction per text, each from a distinct account."""
        target_uri = f"at://{did_of(self.handle)}/app.bsky.feed.post/target"
        added = []
        for text in texts:
            self._n += 1
            handle = f"{prefix}{self._n}-{self.name.replace('_', '-')}.synthetic"
            post = make_post(handle, f"r{self._n}", text, minutes=self._n * spacing,
                             parent_uri=target_uri if kind == "reply" else None,
                             quoted_uri=target_uri if kind == "quote" else None)
            self.replies.append((post, stranger, hidden))
            added.append(post)
        return added

    def url_of(self, post):
        return post["url"]


def interaction_of(post, hidden):
    kind = "reply" if post["reply_parent_uri"] else "quote"
    return {"kind": kind, "uri": post["uri"], "url": post["url"], "did": post["author_did"],
            "handle": post["author_handle"], "text": post["text"], "created_at": post["created_at"],
            "hidden": hidden}


def seed_fixtures(cache_dir, scenarios, repeat_posts=config.REPEAT_POSTS):
    gateway = BlueskyGateway(client=object(), cache_dir=cache_dir, mode="auto")

    def put(namespace, key, value):
        gateway._cached(namespace, key, lambda: value)

    for sc in scenarios:
        target = sc.target
        tdid = target["author_did"]
        put("resolve", sc.handle, tdid)
        put("post", target["uri"], target)
        interactions = [interaction_of(p, hidden) for p, _, hidden in sc.replies]
        put("interactions", target["uri"], interactions)
        relationships = {}
        for post, stranger, _ in sc.replies:
            put("resolve", post["author_handle"], post["author_did"])
            put("post", post["uri"], post)
            relationships[post["author_did"]] = {"follows_target": not stranger,
                                                 "followed_by_target": False, "blocked_by_target": False}
            put("relationships", f"{tdid}|{post['author_did']}",
                {post["author_did"]: relationships[post["author_did"]]})
        all_dids = sorted({i["did"] for i in interactions if i["did"] != tdid})
        put("relationships", tdid + "|" + "|".join(all_dids), relationships)
        strangers = {p["author_did"] for p, s, _ in sc.replies if s}
        profiles = {d: {"did": d, "handle": "", "display_name": "", "description": "", "followers_count": 200,
                        "created_at": "2024-01-01T00:00:00+00:00", "verified": False} for d in strangers}
        profiles[tdid] = {"did": tdid, "handle": sc.handle, "display_name": "", "description": sc.bio,
                          "followers_count": sc.followers, "created_at": "2023-01-01T00:00:00+00:00",
                          "verified": False}
        put("profiles", "|".join(sorted(strangers | {tdid})), profiles)
        put("baseline", f"{tdid}|{target['uri']}", sc.baseline)
        put("history", f"{tdid}|{repeat_posts}|{target['uri']}", sc.history)
    return gateway


INSULTS = ["you are a pathetic clown", "you're a disgusting liar", "your takes are garbage and so are you",
           "shut up, nobody asked you", "you should log off forever, loser", "you are such a fraud",
           "you're an embarrassing joke", "go away, you absolute moron"]
DUNKS = ["lol", "this you?", "🤡", "lmao", "ratio", "👀"]
CRITIQUES = ["I disagree, the evidence on this is mixed", "this policy ignores the evidence",
             "that's not how the law works", "the data says otherwise", "bad idea, this won't work",
             "misleading claim, the source doesn't say that"]
NEUTRAL = ["what is happening in these replies", "first time seeing this account", "wait what",
           "how did this end up on my feed", "following this thread"]
SUPPORT = ["congrats! so proud of you", "well done, amazing work", "thank you for posting this ❤️",
           "love this", "great job!"]


def cycle(items, n):
    return [items[i % len(items)] + ("" if i < len(items) else f" ({i})") for i in range(n)]


def build_scenarios():
    """Returns (scenarios, csv rows)."""
    scenarios, rows = [], []

    def row(url, labels, case, note):
        rows.append({"URL": url, "Labels": labels, "case_type": case, "notes": note})

    sc = Scenario("clear_pile_on", "Hot take: pineapple belongs on pizza and I will die on this hill.")
    insults = sc.add(cycle(INSULTS, 25))
    dunks = sc.add(cycle(DUNKS, 10))
    crit = sc.add(["I disagree, the evidence on pineapple is mixed"] + cycle(CRITIQUES, 4))
    sc.add(["you're a liar and you know it"] * 2, kind="quote")
    follower = sc.add(["you're an idiot lol, see you at dinner"], stranger=False, prefix="f")
    scenarios.append(sc)
    row(sc.target["url"], '["potential-pile-on"]', "clear_pile_on", "strangers insult and dunk on the poster")
    row(insults[0]["url"], '["pile-on-reply"]', "participant_attack", "insult inside a pile-on")
    row(dunks[0]["url"], '["pile-on-reply"]', "participant_dunk", "'lol' inside a pile-on (A2 core case)")
    row(crit[0]["url"], "[]", "participant_critique", "disagreement is protected even inside a pile-on")
    row(follower[0]["url"], "[]", "participant_in_network", "friend's banter: follows the poster")

    sc = Scenario("supportive_viral", "I just defended my PhD!")
    sc.add(cycle(SUPPORT, 40))
    scenarios.append(sc)
    row(sc.target["url"], "[]", "viral_supportive", "many strangers, all congratulating")

    sc = Scenario("funny_viral", "my cat learned to open the fridge and now I live in fear")
    sc.add(cycle(["lmao", "lol", "😂", "💀", "lmaooo"], 40))
    scenarios.append(sc)
    row(sc.target["url"], "[]", "viral_funny", "'lol' laughing WITH the poster: no direct attacks")

    sc = Scenario("public_official", "The right to settle permanently will now be earned, not automatic.",
                  bio="Labour MP for Exampleshire")
    attacks = sc.add(cycle(["you are a disgrace", "shame on you", "you should be ashamed"], 10))
    sc.add(cycle(CRITIQUES, 25))
    sc.add(cycle(NEUTRAL, 15))
    scenarios.append(sc)
    row(sc.target["url"], "[]", "public_official_backlash", "policy criticism of an MP mixed with insults -> review")
    row(attacks[0]["url"], "[]", "participant_in_backlash", "insult, but the thread is review-only, not labeled")

    sc = Scenario("sustained_official", "Our new housing bill passed second reading today.",
                  bio="Labour MP for Otherton")
    returning = sc.add(cycle(["you are a disgrace", "shame on you"], 10))
    sc.add(cycle(CRITIQUES, 25))
    sc.add(cycle(NEUTRAL, 15))
    for k in range(2):
        other = make_post(sc.handle, f"other{k}", f"Constituency surgery this Friday ({k})")
        sc.history.append({"post": other, "interactions": [
            interaction_of(make_post(p["author_handle"], f"h{k}{j}", "you are a disgrace, resign",
                                     parent_uri=other["uri"]), False)
            for j, p in enumerate(returning[:5])]})
    scenarios.append(sc)
    row(sc.target["url"], '["potential-pile-on"]', "sustained_pile_on",
        "same attackers return on the MP's other posts -> sustained harassment")

    sc = Scenario("third_party_screenshot", "look at this take",
                  context={"has_embed": True, "quoted_author": "someone-else.synthetic",
                           "quoted_text": "cats are overrated and should be banned from the internet"})
    tp = sc.add(cycle(["he is such an idiot", "this guy is a clown", "imagine thinking this about cats",
                       "she has never met a cat"], 30))
    scenarios.append(sc)
    row(sc.target["url"], "[]", "third_party_target", "strangers mock the quoted person, not the poster")
    row(tp[0]["url"], "[]", "participant_third_party", "insult aimed at the quoted person")

    sc = Scenario("image_only", "lol", context={"has_embed": True})
    sc.add(cycle(["you're pathetic", "you are such a fraud"], 30))
    scenarios.append(sc)
    row(sc.target["url"], "[]", "context_limited", "image without alt text: human review, no auto label")

    sc = Scenario("low_activity", "quiet tuesday")
    sc.add(["you are a pathetic clown", "lol", "nice"])
    scenarios.append(sc)
    row(sc.target["url"], "[]", "low_activity", "3 replies: below the swarm minimum")

    sc = Scenario("copy_paste_brigade", "Unpopular opinion: tabs are better than spaces.")
    brigade = sc.add(["go back to twitter you clown"] * 12)
    sc.add(cycle(INSULTS, 10))
    sc.add(cycle(NEUTRAL, 5))
    scenarios.append(sc)
    row(sc.target["url"], '["potential-pile-on"]', "copy_paste_brigade", "12 strangers paste the same insult")
    row(brigade[0]["url"], '["pile-on-reply"]', "participant_attack", "copy-pasted insult")

    sc = Scenario("in_network_fight", "ok which one of you ate my leftovers")
    sc.add(cycle(INSULTS, 20), stranger=False, prefix="f")
    scenarios.append(sc)
    row(sc.target["url"], "[]", "in_network", "friends trading insults: no strangers, out of scope")

    sc = Scenario("mass_pile_on", "I think remote work is overrated.")
    sc.add(cycle(INSULTS, 50))
    sc.add([f"how did this end up on my feed, post number {i}" for i in range(150)])
    scenarios.append(sc)
    row(sc.target["url"], '["potential-pile-on"]', "mass_pile_on", "~50 attackers among 200 strangers")

    sc = Scenario("heated_criticism", "New study: coffee is bad for you.")
    sc.add(cycle(["you are a fraud", "you're a liar"], 8))
    sc.add(cycle(CRITIQUES, 30))
    sc.add(cycle(NEUTRAL, 2))
    scenarios.append(sc)
    row(sc.target["url"], "[]", "backlash_review", "mostly criticism with some insults -> review")

    return scenarios, rows
