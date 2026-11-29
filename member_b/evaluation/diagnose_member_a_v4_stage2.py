"""
Component diagnostic: Member A's v4 stage-2 directedness classifier (local NLI, unmodified), scored on
EVERY direct reply/quote of Member B's scenarios against the post-level annotation
(personal_attack == Yes AND directed_at_target == Yes), independent of the thread gates.

This separates classifier errors from policy/threshold errors. It is NOT the labeler's output:
the labeler never runs stage 2 on threads below its volume gate. No threshold or rule is changed.

    .venv-a/bin/python evaluation/diagnose_member_a_v4_stage2.py --split heldout
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from run_member_a_v4 import (A_ROOT, OUT, build_fixtures, confusion, fill_missing_authors,  # noqa: E402
                             handle_of, url_of)
from evaluate import load_split  # noqa: E402
from labeler_adapter import scenario_records  # noqa: E402

sys.path.insert(0, str(A_ROOT))
from pileon.config import ABUSIVE_DIRECTIONS  # noqa: E402
from policy_proposal_labeler import PolicyProposalLabeler  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["heldout", "dev"], default="heldout")
    args = ap.parse_args()
    posts, scen = load_split(args.split)
    records = [fill_missing_authors(r) for r in scenario_records(posts)]
    cache = OUT / f"fixtures_{args.split}_stage2diag"
    index = build_fixtures(records, dict(zip(scen.scenario_id, scen.target_type)), cache)
    lab = PolicyProposalLabeler(None, str(A_ROOT / "labeler-inputs" / "pile-on"), cache_mode="replay",
                                cache_dir=str(cache))
    if lab.classifier.backend == "keyword-fallback":
        raise SystemExit("NLI model not loaded")
    gw = lab.gateway
    ann = posts.set_index("post_id")
    gold, pred_dir, pred_conf, rows = {}, {}, {}, []
    for rec in records:
        sid = rec["scenario_id"]
        info = index[sid]
        root_url = dict(info["roots"])
        for pid, url in info["interactions"]:
            p = gw.get_post(gw.url_to_uri(url))
            parent_uri = p["reply_parent_uri"] or p["quoted_uri"]
            parent = gw.get_post(parent_uri)
            kind = "reply" if p["reply_parent_uri"] else "quote"
            direction = lab.classifier.classify(parent["context"], [p["text"]], [kind])[0]
            confident = direction in ABUSIVE_DIRECTIONS and lab.classifier.is_confident_attack(
                parent["context"], p["text"], kind, direction)
            a, d = ann.loc[pid, "personal_attack"], ann.loc[pid, "directed_at_target"]
            g = ("pile_on" if (a, d) == ("Yes", "Yes") else
                 "not_pile_on" if "No" in (a, d) else "excluded")
            gold[pid] = g
            pred_dir[pid] = direction in ABUSIVE_DIRECTIONS
            pred_conf[pid] = confident
            rows.append({"scenario_id": sid, "post_id": pid, "kind": kind, "gold_attack_directed": g,
                         "direction": direction, "confident_attack": confident, "text": p["text"]})
    out = {
        "split": args.split, "backend": lab.classifier.backend,
        "what_this_is": "stage-2 classifier alone on every direct reply/quote; NOT the labeler's output",
        "gold_definition": "personal_attack==Yes AND directed_at_target==Yes (post level); Uncertain excluded",
        "abusive_direction_vs_gold": confusion(gold, pred_dir),
        "confident_attack_vs_gold": confusion(gold, pred_conf),
        "gold_counts": {k: sum(v == k for v in gold.values()) for k in set(gold.values())},
        "errors": {
            "missed_attacks": [r for r in rows if r["gold_attack_directed"] == "pile_on" and r["direction"] not in ABUSIVE_DIRECTIONS],
            "false_alarms": [r for r in rows if r["gold_attack_directed"] == "not_pile_on" and r["direction"] in ABUSIVE_DIRECTIONS],
        },
    }
    (OUT / f"stage2_diagnostic_{args.split}.json").write_text(json.dumps(out, indent=2, ensure_ascii=False, default=str))
    with open(OUT / f"stage2_diagnostic_{args.split}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for k in ("abusive_direction_vs_gold", "confident_attack_vs_gold"):
        m = out[k]
        print(k, {x: m[x] for x in ("tp", "fp", "fn", "tn", "precision", "recall")})
    print("gold", out["gold_counts"], "missed", len(out["errors"]["missed_attacks"]),
          "false alarms", len(out["errors"]["false_alarms"]))


if __name__ == "__main__":
    main()
