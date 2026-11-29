"""
REFERENCE predictor: the Assignment-2 prototype (discovery.py v4) run OFFLINE on the
evaluation data, using Member B's patched copy (src/discovery_patched.py, two crash fixes only).

This is NOT Member A's labeler. It shows how the existing prototype behaves on the
evaluation set and flags weaknesses early. Its outputs are never used as ground truth.

Offline approximations (documented in docs/evaluation_summary.md):
  * Relationships: answered from `author_relationship_to_target`. `unknown` returns no
    relationship, which discovery.py treats as "stranger" (its documented limitation L1).
  * Profiles/follower counts: unavailable offline, so the sockpuppet and public-figure signals are off.
  * Reply baseline / spike, Bluesky-hidden replies, threadgates: unavailable, so those signals are off.
  * Directedness: transformers/torch are not installed here, so Directedness uses its
    keyword fallback (`pipe is None`). With the NLI model installed, results will differ.
  * Missing timestamps: imputed to the root post's time for this reference ONLY (this
    compresses them into a burst, an optimistic bias for burst features).
Verdict mapping: LIKELY_COORDINATED -> pile_on, NEEDS_REVIEW -> review, else not_pile_on
(min_score = 5, the script's default; NOT tuned on our data).
"""
from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

with contextlib.redirect_stdout(io.StringIO()):
    import discovery_patched as dp  # noqa: E402

MIN_SCORE = 5


class _OfflineGraph:
    def __init__(self, rel):
        self.rel = rel

    def get_relationships(self, params):
        out = []
        for d in params["others"]:
            r = self.rel.get(d)
            if r in (None, "unknown"):
                continue                       # discovery.py then counts d as a stranger
            out.append(NS(did=d, following=r in ("mutual", "following") or None,
                          followed_by=r in ("mutual", "follower") or None, blocking=None))
        return NS(relationships=out)


class _OfflineActor:
    def get_profiles(self, params):
        return NS(profiles=[])


class DiscoveryReference:
    """Wraps discovery_patched.score_swarm as a scenario predictor."""

    def __init__(self, use_directedness: bool = True):
        dp._profiles.clear()
        self.hostile = dp.Hostility(use_model=False)
        self.directed = None
        if use_directedness:
            with contextlib.redirect_stdout(io.StringIO()):
                self.directed = dp.Directedness(dp.DEFAULT_NLI, self.hostile)

    def __call__(self, scenario: dict) -> dict:
        posts = scenario["posts"]
        target = scenario["target_id"]
        root = next(p for p in posts if p["interaction_type"] == "root")
        rel = {p["author_id"]: p["author_relationship_to_target"] for p in posts if p["author_id"]}
        client = NS(app=NS(bsky=NS(graph=_OfflineGraph(rel), actor=_OfflineActor())))
        items = []
        for i, p in enumerate(posts):
            if p["interaction_type"] not in ("reply", "quote", "mention"):
                continue
            items.append({"kind": p["interaction_type"], "did": p["author_id"] or f"anon:{i}",
                          "handle": p["author_id"] or f"anon{i}", "text": p["text"],
                          "created_at": p["timestamp"] or root["timestamp"], "uri": p["post_id"]})
        if not items:
            return {"label": "not_pile_on", "score": 0.0}
        root_author = root["author_id"]
        ctx = {"author": root_author, "text": root["text"], "quoted_author": None, "quoted_text": "",
               "alt": "", "has_embed": False}
        with contextlib.redirect_stdout(io.StringIO()):
            r = dp.score_swarm(client, target, items, self.hostile, directed=self.directed,
                               context=ctx, min_score=MIN_SCORE)
        v = dp.verdict(r["score"], MIN_SCORE)
        label = {"LIKELY_COORDINATED": "pile_on", "NEEDS_REVIEW": "review"}.get(v, "not_pile_on")
        return {"label": label, "score": float(r["score"]), "category": r.get("category"),
                "reasons": r["reasons"]}
