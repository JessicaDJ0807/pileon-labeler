"""
Run Member A's ACTUAL v4 labeler (pileon-labeler/, default local NLI stage 2, default thresholds)
on Member B's synthetic scenarios, through Member A's own replay-fixture infrastructure.

    .venv-a/bin/python evaluation/run_member_a_v4.py --split heldout      # the independent test
    .venv-a/bin/python evaluation/run_member_a_v4.py --split dev          # diagnostics only

What it does
  1. Loads the split with the frozen Member B harness (evaluation/evaluate.py) and builds LABEL-FREE
     scenario records (evaluate.scenario_records drops every ground-truth column).
  2. Converts each record into Member A's fixture format (the same `BlueskyGateway._cached` writer that
     Member A's tests/synthetic.py uses) under results/member_a_v4/fixtures_<split>/.
  3. Runs `PolicyProposalLabeler(..., cache_mode="replay")` on the target post and on every
     reply/quote URL. No network, no login, no label emission, no LLM.
  4. Scores the scenario label with the existing harness (`evaluate_run`): uncertain gold excluded,
     `review` = abstention (coverage reported), missing prediction = error. Held-out runs are logged
     to results/metrics/heldout_eval_log.jsonl as before.
  5. Scores `pile-on-reply` separately against an independently defined reply-level ground truth
     (see REPLY_GT below), built from Member B's post annotations, never from predictions.
  6. Writes a Member-A-format CSV (URL,Labels,case_type,notes) so Member A's own
     test_policy_labeler.py can replay the same fixtures as a cross-check.

Fixture assumptions (metadata our synthetic data does not contain) are listed in FIXTURE_ASSUMPTIONS and
written into the output JSON. Nothing in Member A's code or thresholds is changed.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from member_a_paths import A_ROOT  # noqa: E402
sys.path.insert(0, str(ROOT / "evaluation"))
sys.path.insert(0, str(A_ROOT))

from evaluate import evaluate_run, load_split  # noqa: E402
from labeler_adapter import scenario_records  # noqa: E402
from metrics import wilson  # noqa: E402

from pileon import config as a_config  # noqa: E402  (Member A, unmodified)
from pileon.bsky_api import BlueskyGateway  # noqa: E402
from policy_proposal_labeler import PolicyProposalLabeler  # noqa: E402

OUT = ROOT / "results" / "member_a_v4"
POS, NEG, REVIEW = "pile_on", "not_pile_on", "review"

FIXTURE_ASSUMPTIONS = {
    "handles_and_dids": "author_id syn:user:<S>:<x> -> handle '<s>-<x>.synthetic', did 'did:plc:syn<s><x>'. "
                        "post_id syn:<S>:<pNN> -> rkey '<pNN>'.",
    "placeholder_mentions": "'@target', '@quoted_user' and '@<author local id>' in synthetic text are placeholders "
                            "for a handle; they are replaced by that synthetic account's handle so the labeler "
                            "sees a real mention of the right account. Dev split only (no held-out text has '@').",
    "relationships": "author_relationship_to_target: 'mutual' -> follows and is followed by the target; "
                     "'none' and 'unknown' -> no follow edge (stranger); 'self' -> the target. Never blocked.",
    "interactions": "direct replies to and quotes of a root are the root's interactions (what the API's thread "
                    "and getQuotes calls return). Mentions and nested replies are not returned by those calls "
                    "and are not interactions of the root (held-out has neither).",
    "counts": "reply_count / quote_count = number of direct replies / quotes in the scenario (the full "
              "thread, no sampling).",
    "hidden_and_threadgate": "no reply is Bluesky-hidden; no threadgate (not represented in our data).",
    "profiles": "strangers: 200 followers, account created 2024-01-01, not verified, empty bio (Member A's "
                "synthetic default). So the sockpuppet / new-account signal is never present.",
    "target_profile": "500 followers, created 2023-01-01, not verified, empty bio; if scenario metadata "
                      "target_type == 'public_figure' then 100,000 followers (>= Member A's 50k public-figure "
                      "rule). target_type is profile metadata, not the outcome label.",
    "baseline_replies": "median replies on the author's other posts = 1 (Member A's synthetic default).",
    "history": "the author's other posts = the scenario's other roots by the same target (dev S007 only); "
                "otherwise none, so the stage-3 repeat check finds nothing.",
    "missing_author": "a blank author_id (dev S050, 2 replies) becomes a distinct anonymous stranger account.",
    "context": "a root that quotes a 'context' post gets has_embed, quoted_author and quoted_text from it.",
}

# Reply-level ground truth for `pile-on-reply` (Member A's label definition: a stranger's reply or
# quote that personally attacks the author of a pile-on), derived ONLY from Member B annotations:
#   positive  = scenario pile_on == Yes AND direct reply/quote AND personal_attack == Yes AND
#               directed_at_target == Yes AND author is a stranger (relationship none/unknown)
#   negative  = any interaction in a pile_on == No scenario, or personal_attack == No, or
#               directed_at_target == No
#   excluded  = scenario Uncertain, or post-level Uncertain, or an attacking in-network ('mutual') author
REPLY_GT = "see module source: REPLY_GT comment"


def _local(author_id: str) -> tuple[str, str]:
    _, _, sid, local = author_id.split(":")
    return sid.lower(), local.lower()


def fill_missing_authors(rec: dict) -> dict:
    """A blank author_id (deliberately missing metadata, dev S050) becomes its own anonymous account."""
    for p in rec["posts"]:
        if not p.get("author_id"):
            p["author_id"] = f"syn:user:{rec['scenario_id']}:anon{rkey_of(p['post_id'])}"
    return rec


def handle_of(author_id: str) -> str:
    sid, local = _local(author_id)
    return f"{sid}-{local}.synthetic"


def did_of(author_id: str) -> str:
    sid, local = _local(author_id)
    return f"did:plc:syn{sid}{local}"


def rkey_of(post_id: str) -> str:
    return post_id.split(":")[-1]


def uri_of(row) -> str:
    return f"at://{did_of(row['author_id'])}/app.bsky.feed.post/{rkey_of(row['post_id'])}"


def url_of(row) -> str:
    return f"https://bsky.app/profile/{handle_of(row['author_id'])}/post/{rkey_of(row['post_id'])}"


def resolve_placeholders(text: str, rec: dict) -> str:
    sid = rec["scenario_id"]
    by_local = {_local(p["author_id"])[1]: p["author_id"] for p in rec["posts"]}
    quoted = next((p["author_id"] for p in rec["posts"] if p["interaction_type"] == "context"), None)

    def sub(m):
        name = m.group(1).lower()
        if name == "target":
            return "@" + handle_of(rec["target_id"])
        if name == "quoted_user" and quoted:
            return "@" + handle_of(quoted)
        if name in by_local:
            return "@" + handle_of(by_local[name])
        return m.group(0)
    # only whole-token mentions (not obfuscation like 'p@thetic')
    return re.sub(r"(?<![\w])@(target|quoted_user|[a-z]\d+)\b", sub, text or "", flags=re.I) if sid else text


def ts(value: str):
    return value or None


def build_fixtures(records: list[dict], target_types: dict, cache_dir: Path) -> dict:
    """Write fixtures for every scenario; return {scenario_id: {roots, interactions(urls)}} (no labels)."""
    shutil.rmtree(cache_dir, ignore_errors=True)
    gw = BlueskyGateway(client=object(), cache_dir=cache_dir, mode="auto")

    def put(ns, key, value):
        gw._cached(ns, key, lambda: value)

    index = {}
    for rec in records:
        posts = {p["post_id"]: p for p in rec["posts"]}
        tid = rec["target_id"]
        tdid = did_of(tid)
        roots = [p for p in rec["posts"] if p["interaction_type"] == "root" and p["author_id"] == tid]
        rel_of = {p["author_id"]: p.get("author_relationship_to_target", "") for p in rec["posts"]}

        def norm(p, reply_parent=None, quoted=None, n_rep=0, n_quo=0, context=None):
            ctx = {"author": handle_of(p["author_id"]), "text": re.sub(r"\s+", " ", resolve_placeholders(p["text"], rec)),
                   "quoted_author": None, "quoted_text": "", "alt": "", "has_embed": False}
            ctx.update(context or {})
            return {"uri": uri_of(p), "cid": "bafy" + rkey_of(p["post_id"]), "url": url_of(p),
                    "author_did": did_of(p["author_id"]), "author_handle": handle_of(p["author_id"]),
                    "text": resolve_placeholders(p["text"], rec), "created_at": ts(p["timestamp"]),
                    "reply_parent_uri": reply_parent, "reply_root_uri": reply_parent, "quoted_uri": quoted,
                    "reply_count": n_rep, "quote_count": n_quo, "threadgated": False, "context": ctx}

        root_info = {}
        for root in roots:
            rid = root["post_id"]
            direct = [p for p in rec["posts"] if p["interaction_type"] in ("reply", "quote")
                      and ((p["interaction_type"] == "reply" and p["reply_to_id"] == rid)
                           or (p["interaction_type"] == "quote" and p["quoted_post_id"] == rid))]
            n_rep = sum(p["interaction_type"] == "reply" for p in direct)
            context = None
            if root.get("quoted_post_id") and root["quoted_post_id"] in posts:
                q = posts[root["quoted_post_id"]]
                context = {"has_embed": True, "quoted_author": handle_of(q["author_id"]),
                           "quoted_text": resolve_placeholders(q["text"], rec)}
            root_post = norm(root, quoted=uri_of(posts[root["quoted_post_id"]]) if context else None,
                             n_rep=n_rep, n_quo=len(direct) - n_rep, context=context)
            inter, inter_posts = [], []
            for p in direct:
                kind = p["interaction_type"]
                pp = norm(p, reply_parent=root_post["uri"] if kind == "reply" else None,
                          quoted=root_post["uri"] if kind == "quote" else None)
                inter_posts.append((p, pp))
                inter.append({"kind": kind, "uri": pp["uri"], "url": pp["url"], "did": pp["author_did"],
                              "handle": pp["author_handle"], "text": pp["text"], "created_at": pp["created_at"],
                              "hidden": False})
            root_info[rid] = (root, root_post, inter, inter_posts)

        for rid, (root, root_post, inter, inter_posts) in root_info.items():
            put("resolve", handle_of(tid), tdid)
            put("post", root_post["uri"], root_post)
            put("interactions", root_post["uri"], inter)
            rels = {}
            for p, pp in inter_posts:
                put("resolve", pp["author_handle"], pp["author_did"])
                put("post", pp["uri"], pp)
                if pp["author_did"] == tdid:
                    continue
                mutual = rel_of.get(p["author_id"]) == "mutual"
                rels[pp["author_did"]] = {"follows_target": mutual, "followed_by_target": mutual,
                                          "blocked_by_target": False}
                put("relationships", f"{tdid}|{pp['author_did']}", {pp["author_did"]: rels[pp["author_did"]]})
            all_dids = sorted({i["did"] for i in inter if i["did"] != tdid})
            put("relationships", tdid + "|" + "|".join(all_dids), rels)
            strangers = {d for d in all_dids if not rels[d]["follows_target"] and not rels[d]["followed_by_target"]}
            profiles = {d: {"did": d, "handle": "", "display_name": "", "description": "", "followers_count": 200,
                            "created_at": "2024-01-01T00:00:00+00:00", "verified": False} for d in strangers}
            profiles[tdid] = {"did": tdid, "handle": handle_of(tid), "display_name": "", "description": "",
                              "followers_count": 100_000 if target_types.get(rec["scenario_id"]) == "public_figure" else 500,
                              "created_at": "2023-01-01T00:00:00+00:00", "verified": False}
            put("profiles", "|".join(sorted(strangers | {tdid})), profiles)
            put("baseline", f"{tdid}|{root_post['uri']}", 1)
            history = [{"post": o_post, "interactions": o_inter}
                       for orid, (_, o_post, o_inter, _) in root_info.items() if orid != rid]
            put("history", f"{tdid}|{a_config.REPEAT_POSTS}|{root_post['uri']}", history)

        index[rec["scenario_id"]] = {
            "roots": [(rid, url_of(r[0])) for rid, r in root_info.items()],
            "interactions": [(p["post_id"], pp["url"]) for r in root_info.values() for p, pp in r[3]],
            "unconverted": [p["post_id"] for p in rec["posts"]
                            if p["interaction_type"] in ("reply", "quote", "mention")
                            and p["post_id"] not in {q["post_id"] for r in root_info.values() for q, _ in r[3]}],
        }
    return index


class V4Predictor:
    """predict(scenario_record) -> {"label", "score", "post_labels"}; traces kept for error analysis."""

    def __init__(self, labeler: PolicyProposalLabeler, index: dict):
        self.labeler, self.index, self.traces = labeler, index, {}

    def __call__(self, rec: dict) -> dict:
        sid = rec["scenario_id"]
        info = self.index[sid]
        post_labels, root_traces, labels_any, review_any, score = {}, [], False, False, None
        for rid, url in info["roots"]:
            t = self.labeler.explain(url)
            ev = self.labeler._evidence.get(self.labeler.gateway.url_to_uri(url))
            d = getattr(ev, "directedness", None)
            share = None
            if d is not None:
                share = d.attack_share + (d.mockery_share if d.attack_share >= self.labeler.thresholds.mockery_min_attack_share else 0)
                score = max(score or 0.0, share)
            post_labels[rid] = t["labels"]
            labels_any |= a_config.LABEL_TARGET in t["labels"]
            review_any |= bool((t["as_target"] or {}).get("needs_review"))
            root_traces.append({"post_id": rid, "labels": t["labels"],
                                "category": t["as_target"]["category"], "reasons": t["as_target"]["reasons"],
                                "abuse_share": None if share is None else round(share, 3),
                                "directedness_counts": None if d is None else d.counts,
                                "critique_share": None if d is None else d.critique_share,
                                "third_party_share": None if d is None else d.third_party_share,
                                "sample_size": None if d is None else d.sample_size})
        replies = []
        for pid, url in info["interactions"]:
            t = self.labeler.explain(url)
            post_labels[pid] = t["labels"]
            part = t["as_participant"] or {}
            replies.append({"post_id": pid, "labels": t["labels"], "direction": part.get("direction"),
                            "parent_category": part.get("parent_category"), "reasons": part.get("reasons")})
        label = POS if labels_any else (REVIEW if review_any else NEG)
        self.traces[sid] = {"scenario_id": sid, "label": label, "roots": root_traces, "replies": replies,
                            "unconverted_posts": info["unconverted"]}
        return {"label": label, "score": score, "post_labels": post_labels}


def reply_ground_truth(posts, scen) -> dict:
    """post_id -> 'pile_on' | 'not_pile_on' | 'excluded:<reason>' (Member B annotations only)."""
    pile = dict(zip(scen.scenario_id, scen.pile_on))
    out = {}
    for r in posts[posts.interaction_type.isin(["reply", "quote"])].itertuples():
        sp = pile[r.scenario_id]
        if sp == "Uncertain":
            out[r.post_id] = "excluded:scenario_uncertain"
        elif "Uncertain" in (r.personal_attack, r.directed_at_target):
            out[r.post_id] = "excluded:post_uncertain"
        elif sp == "No" or "No" in (r.personal_attack, r.directed_at_target):
            out[r.post_id] = "not_pile_on"
        elif r.author_relationship_to_target == "mutual":
            out[r.post_id] = "excluded:in_network_attacker"
        else:
            out[r.post_id] = "pile_on"
    return out


def confusion(gold: dict, pred: dict) -> dict:
    tp = fp = fn = tn = 0
    for k, g in gold.items():
        if g not in (POS, NEG):
            continue
        p = pred.get(k, False)
        tp += g == POS and p
        fp += g == NEG and p
        fn += g == POS and not p
        tn += g == NEG and not p
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    f1 = 2 * prec * rec / (prec + rec) if prec and rec else None
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": prec, "recall": rec, "f1": f1,
            "fpr": fp / (fp + tn) if fp + tn else None,
            "precision_ci95": wilson(tp, tp + fp) if tp + fp else None,
            "recall_ci95": wilson(tp, tp + fn) if tp + fn else None}


def write_member_a_csv(path: Path, posts, scen, index, reply_gt):
    """Member A's data.csv format, so their own test_policy_labeler.py can replay the same fixtures."""
    pile = dict(zip(scen.scenario_id, scen.pile_on))
    bucket = dict(zip(scen.scenario_id, scen.bucket))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["URL", "Labels", "case_type", "notes"])
        w.writeheader()
        for sid, info in index.items():
            for rid, url in info["roots"]:
                lab = {"Yes": '["potential-pile-on"]', "No": "[]"}.get(pile[sid], "")   # '' = not scored
                w.writerow({"URL": url, "Labels": lab, "case_type": f"scenario:{bucket[sid]}", "notes": f"{sid} root"})
            for pid, url in info["interactions"]:
                g = reply_gt.get(pid, "")
                lab = '["pile-on-reply"]' if g == POS else "[]" if g == NEG else ""
                w.writerow({"URL": url, "Labels": lab, "case_type": f"reply:{bucket[sid]}", "notes": pid})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", choices=["heldout", "dev"], default="heldout")
    ap.add_argument("--no-nli", action="store_true", help="keyword fallback (diagnostic only, not the v4 default)")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    posts, scen = load_split(args.split)
    records = [fill_missing_authors(r) for r in scenario_records(posts)]   # label-free
    target_types = dict(zip(scen.scenario_id, scen.target_type))   # profile metadata only
    cache_dir = OUT / f"fixtures_{args.split}"
    index = build_fixtures(records, target_types, cache_dir)

    t0 = time.perf_counter()
    labeler = PolicyProposalLabeler(None, str(A_ROOT / "labeler-inputs" / "pile-on"), cache_mode="replay",
                                    cache_dir=str(cache_dir), use_nli=not args.no_nli)
    init_s = time.perf_counter() - t0
    if not args.no_nli and labeler.classifier.backend == "keyword-fallback":
        raise SystemExit("NLI model failed to load: refusing to report keyword fallback as the v4 labeler")
    predictor = V4Predictor(labeler, index)
    run_name = "A_v4_nli" if not args.no_nli else "A_v4_keyword_DIAGNOSTIC"
    desc = (f"Member A v4 PolicyProposalLabeler (pileon-labeler commit 2519c39), replay of Member B fixtures, "
            f"stage2={labeler.classifier.backend}, default thresholds")
    try:
        import psutil
        proc = psutil.Process()
    except ImportError:
        proc = None
    t1 = time.perf_counter()
    result = evaluate_run(run_name, args.split, predict=predictor, description=desc)
    run_s = time.perf_counter() - t1

    reply_gt = reply_ground_truth(posts, scen)
    reply_pred = {pid: a_config.LABEL_REPLY in labs
                  for tr in predictor.traces.values() for r in tr["replies"] for pid, labs in [(r["post_id"], r["labels"])]}
    gold_counts = {}
    for g in reply_gt.values():
        gold_counts[g] = gold_counts.get(g, 0) + 1
    target_gold = {sid: {"Yes": POS, "No": NEG}.get(p, "excluded:uncertain") for sid, p in zip(scen.scenario_id, scen.pile_on)}
    target_pred_strict = {sid: tr["label"] == POS for sid, tr in predictor.traces.items()}
    summary = {
        "run": run_name, "split": args.split, "labeler": desc,
        "thresholds": labeler.thresholds.__dict__,
        "scenario_level_from_harness": {k: result["scenario_level"][k] for k in ("counts", "metrics")
                                        if k in result["scenario_level"]},
        "potential_pile_on_review_as_negative": confusion(target_gold, target_pred_strict),
        "prediction_distribution": {lab: sum(tr["label"] == lab for tr in predictor.traces.values())
                                    for lab in (POS, NEG, REVIEW)},
        "category_distribution": {},
        "pile_on_reply": confusion(reply_gt, reply_pred),
        "pile_on_reply_gold_counts": gold_counts,
        "reply_gt_definition": ("positive = pile_on==Yes scenario AND direct reply/quote AND personal_attack==Yes "
                                "AND directed_at_target==Yes AND stranger author; negative = pile_on==No scenario "
                                "or attack/directed == No; excluded = any Uncertain, or in-network attacker"),
        "cost": {"model_init_s": round(init_s, 2), "run_s": round(run_s, 2),
                 "mean_s_per_scenario": round(run_s / len(records), 3),
                 "nli_items_classified": labeler.classifier.items_classified,
                 "peak_rss_mb": round(proc.memory_info().rss / 1e6, 1) if proc else None,
                 "device": str(getattr(getattr(labeler.classifier, "pipe", None), "device", "none")),
                 "api_calls": labeler.gateway.stats.api_calls},
        "fixture_assumptions": FIXTURE_ASSUMPTIONS,
        "prediction_errors": result["prediction_errors"],
    }
    for tr in predictor.traces.values():
        for r in tr["roots"]:
            summary["category_distribution"][r["category"]] = summary["category_distribution"].get(r["category"], 0) + 1
    (OUT / f"{run_name}_{args.split}_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    with open(OUT / f"{run_name}_{args.split}_traces.jsonl", "w", encoding="utf-8") as fh:
        for sid in sorted(predictor.traces):
            fh.write(json.dumps(predictor.traces[sid], ensure_ascii=False, default=str) + "\n")
    with open(OUT / f"{run_name}_{args.split}_reply_predictions.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["scenario_id", "post_id", "gold", "predicted_labels", "direction", "parent_category"])
        for sid in sorted(predictor.traces):
            for r in predictor.traces[sid]["replies"]:
                w.writerow([sid, r["post_id"], reply_gt.get(r["post_id"], ""), json.dumps(r["labels"]),
                            r["direction"], r["parent_category"]])
    write_member_a_csv(OUT / f"member_a_format_{args.split}.csv", posts, scen, index, reply_gt)

    m = summary["potential_pile_on_review_as_negative"]
    print(json.dumps({"scenario_harness": summary["scenario_level_from_harness"],
                      "predictions": summary["prediction_distribution"],
                      "categories": summary["category_distribution"],
                      "potential_pile_on(review=neg)": {k: m[k] for k in ("tp", "fp", "fn", "tn")},
                      "pile_on_reply": {k: summary["pile_on_reply"][k] for k in ("tp", "fp", "fn", "tn")},
                      "reply_gold": gold_counts, "cost": summary["cost"],
                      "errors": result["prediction_errors"]}, indent=1, default=str))


if __name__ == "__main__":
    main()
