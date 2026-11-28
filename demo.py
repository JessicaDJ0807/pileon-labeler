"""
Print the labeler's decision for one or more URLs. Handles are redacted.

    python demo.py <url> [<url> ...] --mode replay
"""

import argparse
import logging
import textwrap

from pileon import config
from pileon.bsky_api import CacheMiss
from pileon.text_rules import redact_handles
from policy_proposal_labeler import PolicyProposalLabeler


def show(labeler, url):
    trace = labeler.explain(url)
    uri = labeler.gateway.url_to_uri(url)
    post = labeler.gateway.get_post(uri) or {}
    print("=" * 88)
    print(f"POST  {redact_handles(post.get('text', '(unavailable)'))[:160]!r}")
    print(f"      {post.get('reply_count', 0)} replies, {post.get('quote_count', 0)} quotes (API totals)")
    target = trace["as_target"] or {}
    evidence = labeler._evidence.get(uri)
    if evidence and evidence.behavior:
        b = evidence.behavior
        print(f"\nSTAGE 1 behaviour  score={b.score} (gate {labeler.thresholds.behavior_gate})")
        print(f"  strangers {b.n_strangers}/{b.n_accounts} ({b.stranger_ratio:.0%}), burst {b.burst} in 60 min, "
              f"spike {b.spike}x, quotes {b.n_quotes}, hidden by Bluesky {b.n_hidden}, "
              f"copy clusters {len(b.copy_clusters)}, sockpuppets {b.sockpuppet_ratio:.0%}")
    if evidence and evidence.directedness:
        d = evidence.directedness
        print(f"\nSTAGE 2 directedness  ({d.backend}, sample {d.sample_size})")
        print(f"  counts {d.counts}")
        print(f"  attack {d.attack_share:.0%}  mockery {d.mockery_share:.0%}  critique {d.critique_share:.0%}  "
              f"third-party {d.third_party_share:.0%}  support {d.support_share:.0%}")
        if evidence.public_figure:
            print(f"  public figure: {evidence.public_figure}")
    if evidence and evidence.repeat:
        print(f"\nSTAGE 3 repeat  checked {evidence.repeat.checked_posts} other posts, "
              f"{len(evidence.repeat.returning)} attacker(s) returned")
    print(f"\nDECISION as target: {target.get('category')}"
          + ("  -> HUMAN REVIEW" if target.get("needs_review") else ""))
    for reason in target.get("reasons", []):
        print(textwrap.fill(redact_handles(reason), 88, initial_indent="  - ", subsequent_indent="    "))
    participant = trace["as_participant"]
    if participant:
        print(f"\nDECISION as reply: parent is '{participant['parent_category']}', "
              f"direction '{participant['direction']}'")
        for reason in participant["reasons"]:
            print(f"  - {reason}")
    print(f"\nLABELS  {trace['labels'] or '[] (no label)'}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("urls", nargs="+")
    parser.add_argument("--input-dir", default="labeler-inputs/pile-on")
    parser.add_argument("--mode", default="replay", choices=["auto", "live", "replay"])
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument("--no-nli", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    client = None
    if args.mode != "replay":
        from dotenv import load_dotenv
        from pileon.session import login
        load_dotenv(override=True)
        client = login()
    labeler = PolicyProposalLabeler(client, args.input_dir, cache_mode=args.mode,
                                    cache_dir=args.cache_dir, use_nli=not args.no_nli)
    for url in args.urls:
        try:
            show(labeler, url)
        except CacheMiss as exc:
            print(f"error: {exc}")
    print("=" * 88)
    print(f"labels defined by this labeler: {', '.join(config.ALL_LABELS)}")


if __name__ == "__main__":
    main()
