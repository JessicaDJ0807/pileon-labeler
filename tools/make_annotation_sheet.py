"""
Make a blank annotation sheet: one row per target post plus a sample of its replies.
No predictions are included, so annotation is blind.

    python tools/make_annotation_sheet.py --urls https://bsky.app/profile/a/post/1 ...
    python tools/make_annotation_sheet.py --candidates harassment_candidates.json
    python tools/make_annotation_sheet.py --urls-file targets.txt --replies-per-post 15
"""

import argparse
import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

from pileon.bsky_api import BlueskyGateway  # noqa: E402
from pileon.session import login  # noqa: E402


def get_urls(args):
    urls = list(args.urls or [])
    if args.urls_file:
        urls += [line.strip() for line in open(args.urls_file, encoding="utf-8") if line.strip()]
    if args.candidates:
        data = json.load(open(args.candidates, encoding="utf-8"))
        urls += [r["post_url"] for r in data.get("results", []) if r.get("type") == "post_swarm"]
    return list(dict.fromkeys(urls))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--urls", nargs="*")
    parser.add_argument("--urls-file")
    parser.add_argument("--candidates", help="harassment_candidates.json from the discovery script")
    parser.add_argument("--replies-per-post", type=int, default=15)
    parser.add_argument("--cache-dir", default="fixtures")
    parser.add_argument("--out", default="annotation_sheet.csv")
    args = parser.parse_args()

    load_dotenv(override=True)
    gateway = BlueskyGateway(login(), args.cache_dir, "auto")
    rng = random.Random(0)
    rows = []
    for url in get_urls(args):
        uri = gateway.url_to_uri(url)
        post = gateway.get_post(uri)
        if post is None:
            print(f"skip (unavailable): {url}")
            continue
        rows.append({"URL": url, "Labels": "", "case_type": "", "role": "target", "kind": "post",
                     "text": post["text"][:280], "parent_text": "", "notes": ""})
        interactions = [i for i in gateway.get_interactions(uri) if i["did"] != post["author_did"]]
        for it in rng.sample(interactions, min(len(interactions), args.replies_per_post)):
            rows.append({"URL": it["url"], "Labels": "", "case_type": "", "role": "participant",
                         "kind": it["kind"], "text": it["text"][:280], "parent_text": post["text"][:140],
                         "notes": "hidden by Bluesky" if it.get("hidden") else ""})
        print(f"{url}: 1 target + {min(len(interactions), args.replies_per_post)} replies/quotes")

    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else ["URL", "Labels"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} rows to {args.out} (fill Labels with a JSON list, e.g. [] or "
          f'["potential-pile-on"])')


if __name__ == "__main__":
    main()
