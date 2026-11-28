"""
Turns the evidence into a category and labels.

decide() has no I/O, so --sweep can rerun it with other thresholds for free.
Only posts are labeled, never accounts.
"""

import random
from collections import Counter
from dataclasses import asdict, dataclass, field

from . import config
from .config import ABUSIVE_DIRECTIONS, Category, Thresholds
from .signals import BehaviorSignals, split_strangers
from .text_rules import THIRD_PERSON, is_insult, says_you


@dataclass
class DirectednessEvidence:
    sample_size: int
    counts: dict
    attack_share: float
    mockery_share: float
    critique_share: float
    support_share: float
    third_party_share: float
    total_strangers: int         # scaled up to the API totals
    directions: dict             # uri -> label, sampled items only
    abusive_dids: list
    backend: str


@dataclass
class RepeatEvidence:
    checked_posts: int
    returning: dict = field(default_factory=dict)   # did -> urls of other posts attacked

    def sustained_attackers(self, thresholds: Thresholds) -> int:
        return sum(len(urls) >= thresholds.repeat_min_other_posts for urls in self.returning.values())


@dataclass
class PostEvidence:
    post: dict
    behavior: BehaviorSignals = None
    public_figure: str = None
    context_limited: bool = False
    directedness: DirectednessEvidence = None
    repeat: RepeatEvidence = None


@dataclass
class Decision:
    category: str
    labels: list
    reasons: list
    needs_directedness: bool = False
    needs_repeat: bool = False

    @property
    def needs_review(self) -> bool:
        return self.category in config.REVIEW_CATEGORIES

    def to_dict(self):
        out = asdict(self)
        out["needs_review"] = self.needs_review
        return out


def take_sample(strangers, size=config.DIRECTED_SAMPLE,
                hidden_size=config.HIDDEN_SAMPLE, seed=config.SAMPLE_SEED):
    """First post per stranger, with hidden replies over-sampled. Returns (pool, hidden, visible)."""
    first = {}
    for it in sorted(strangers, key=lambda x: x["created_at"] or ""):
        if it["text"].strip() and it["did"] not in first:
            first[it["did"]] = it
    pool = list(first.values())
    hidden = [i for i in pool if i.get("hidden")][:hidden_size]
    visible = [i for i in pool if not i.get("hidden")]
    visible = random.Random(seed).sample(visible, min(len(visible), size - len(hidden)))
    return pool, hidden, visible


def summarize(pool, hidden_sample, visible_sample, labels, stranger_ratio,
              api_total, n_strangers, backend) -> DirectednessEvidence:
    # reweight so the over-sampled hidden replies count at their real share
    sample = hidden_sample + visible_sample
    n_hidden_pool = sum(bool(i.get("hidden")) for i in pool)
    w_hidden = n_hidden_pool / len(hidden_sample) if hidden_sample else 0.0
    w_visible = (len(pool) - n_hidden_pool) / len(visible_sample) if visible_sample else 0.0

    def share(wanted):
        weight = sum((w_hidden if it.get("hidden") else w_visible)
                     for it, lab in zip(sample, labels) if lab in wanted)
        return weight / len(pool) if pool else 0.0

    return DirectednessEvidence(
        sample_size=len(sample),
        counts=dict(Counter(labels)),
        attack_share=round(share({"poster"}), 3),
        mockery_share=round(share({"mockery"}), 3),
        critique_share=round(share({"critique"}), 3),
        support_share=round(share({"support"}), 3),
        third_party_share=round(share({"third_party"}), 3),
        total_strangers=max(n_strangers, int(stranger_ratio * api_total)),
        directions={it["uri"]: lab for it, lab in zip(sample, labels)},
        abusive_dids=sorted({it["did"] for it, lab in zip(sample, labels) if lab in ABUSIVE_DIRECTIONS}),
        backend=backend,
    )


def hidden_insult_override(item: dict, label: str) -> str:
    """Bluesky already hid it as low quality and it contains an insult: count it as an attack,
    unless it is clearly about someone else."""
    if item.get("hidden") and label in {"critique", "neutral"} and is_insult(item["text"]) \
            and not (THIRD_PERSON.search(item["text"]) and not says_you(item["text"])):
        return "poster"
    return label


def assess_directedness(bundle, behavior: BehaviorSignals, classifier) -> DirectednessEvidence:
    post = bundle["post"]
    strangers = split_strangers(bundle["interactions"], bundle["relationships"], post["author_did"])
    pool, hidden, visible = take_sample(strangers)
    sample = hidden + visible
    labels = classifier.classify(post["context"], [i["text"] for i in sample], [i["kind"] for i in sample])
    labels = [hidden_insult_override(it, lab) for it, lab in zip(sample, labels)]
    api_total = (post.get("reply_count") or 0) + (post.get("quote_count") or 0)
    return summarize(pool, hidden, visible, labels, behavior.stranger_ratio,
                                api_total, behavior.n_strangers, classifier.backend)


def assess_repeat(history, abusive_dids, classifier) -> RepeatEvidence:
    """Check if this post's attackers also attack the poster on their other posts."""
    attackers = set(abusive_dids)
    returning = {}
    for entry in history:
        found = [i for i in entry["interactions"] if i["did"] in attackers]
        if not found:
            continue
        labels = classifier.classify(entry["post"]["context"], [i["text"] for i in found],
                                     [i["kind"] for i in found])
        for it, lab in zip(found, labels):
            if lab in ABUSIVE_DIRECTIONS:
                returning.setdefault(it["did"], set()).add(entry["post"]["url"])
    return RepeatEvidence(checked_posts=len(history),
                          returning={d: sorted(u) for d, u in returning.items()})


def abuse_share(d: DirectednessEvidence, t: Thresholds) -> float:
    mockery = d.mockery_share if d.attack_share >= t.mockery_min_attack_share else 0.0
    return d.attack_share + mockery


def estimated_attackers(d: DirectednessEvidence, t: Thresholds) -> int:
    return int(abuse_share(d, t) * d.total_strangers)


def decide(ev: PostEvidence, t: Thresholds = config.DEFAULT_THRESHOLDS) -> Decision:
    if ev.post is None:
        return Decision(Category.UNAVAILABLE, [], ["post unavailable (deleted, blocked or not found)"])
    post = ev.post
    api_total = (post.get("reply_count") or 0) + (post.get("quote_count") or 0)
    if api_total < t.min_interactions:
        return Decision(Category.LOW_ACTIVITY, [],
                        [f"only {api_total} replies+quotes (< {t.min_interactions}); not checked further"])

    b = ev.behavior
    if b is None:   # can happen if min_interactions changed after caching
        return Decision(Category.LOW_ACTIVITY, [], ["stage 1 not computed for this post"])
    reasons = list(b.reasons)
    if b.n_strangers < t.min_strangers:
        return Decision(Category.NO_SWARM, [], reasons + [f"gate: only {b.n_strangers} strangers"])
    if b.score < t.behavior_gate:
        return Decision(Category.NO_SWARM, [],
                        reasons + [f"gate: behaviour score {b.score} < {t.behavior_gate}; stage 2 skipped"])
    if b.positive_ratio > t.supportive_share:
        return Decision(Category.SUPPORTIVE, [], reasons + ["gate: mostly positive (support / congrats)"])

    d = ev.directedness
    if d is None:
        return Decision("pending", [], reasons, needs_directedness=True)

    share = abuse_share(d, t)
    attackers = estimated_attackers(d, t)
    reasons.append(f"stage 2 ({d.backend}, n={d.sample_size}): {share:.0%} of strangers attack or mock "
                   f"the poster (~{attackers} accounts), {d.critique_share:.0%} criticise the post, "
                   f"{d.third_party_share:.0%} target someone else, {d.support_share:.0%} support")
    if ev.public_figure:
        reasons.append(f"public figure ({ev.public_figure}): stricter threshold, no volume-only shortcut")

    if ev.context_limited and (share >= t.review_share or attackers >= t.mass_attackers):
        return Decision(Category.CONTEXT_LIMITED, [], reasons + [
            "post is mostly an image/link with little text: the model cannot tell whether replies "
            "target the poster or the person shown -> human review"])

    label_share = t.label_share_public if ev.public_figure else t.label_share
    sampled_abusive = sum(d.counts.get(k, 0) for k in ABUSIVE_DIRECTIONS)
    if share >= label_share and attackers < t.min_attackers_to_label:
        reasons.append(f"high share ({share:.0%}) but only ~{attackers} attackers (< {t.min_attackers_to_label}): "
                       f"a heated argument rather than a swarm, so no automatic label")
    if share >= label_share and attackers >= t.min_attackers_to_label:
        category = Category.PILE_ON
        reasons.append(f"{share:.0%} >= {label_share:.0%} label threshold, ~{attackers} attackers")
    elif (not ev.public_figure and attackers >= t.mass_attackers and sampled_abusive >= t.mass_min_sampled
          and d.critique_share < t.mass_max_critique and d.third_party_share <= t.mass_max_third_party):
        category = Category.MASS_PILE_ON
        reasons.append(f"low share, but ~{attackers} strangers attacking one person is a pile-on")
    elif share >= t.review_share or attackers >= t.mass_attackers:
        if ev.repeat is None:
            return Decision("pending", [], reasons, needs_repeat=True)
        sustained = ev.repeat.sustained_attackers(t)
        if sustained >= t.repeat_min_attackers:
            category = Category.SUSTAINED
            reasons.append(f"{sustained} attackers returned on {t.repeat_min_other_posts}+ of the poster's "
                           f"other posts (sustained harassment)")
        else:
            category = Category.BACKLASH
            reasons.append(f"backlash: abuse mixed with criticism; repeat check found {sustained} returning "
                           f"attacker(s) on {ev.repeat.checked_posts} other posts -> human review")
    else:
        main = max(d.counts, key=d.counts.get) if d.counts else "neutral"
        category = Category.NOT_DIRECTED
        reasons.append(f"gate: only {share:.0%} attack the poster; most interactions are '{main}' "
                       f"(viral / third-party target / support)")

    labels = [config.LABEL_TARGET] if category in config.LABELED_CATEGORIES else []
    return Decision(category, labels, reasons)
