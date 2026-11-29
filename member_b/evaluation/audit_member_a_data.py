"""
Independent audit of Member A's labeled test set (`member A/data.csv`). READ-ONLY: it never
modifies Member A's files or labels; it only reports and builds a human review queue.

  python evaluation/audit_member_a_data.py

Outputs
  results/member_a_dataset_audit.json          structural checks, counts, rule violations, flags
  results/member_a_dataset_summary.csv         per-thread summary (24 conversations)
  results/member_a_annotation_review_queue.csv prioritized rows for 2-reviewer verification

Thread reconstruction: data.csv has no conversation id. Rows are ordered as target post followed
by its replies/quotes; the script assigns `thread_id` by that order AND verifies it by checking
that every reply's `parent_text` is a prefix of the preceding target's text.
"""
from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from member_a_paths import A_ROOT, REAL_DATA, V3_DIR, display  # noqa: E402

SRC = REAL_DATA
OUT = ROOT / "results"
SEED = 5342
EXPECTED_COLUMNS = ["URL", "Labels", "case_type", "role", "kind", "text", "parent_text", "notes"]
VALID_LABELS = {(), ("potential-pile-on",), ("pile-on-reply",)}
POSITIVE_REPLY_TYPES = {"participant_attack", "participant_dunk"}
POSITIVE_TARGET_TYPES = {"clear_pile_on"}
# notes wording that signals personal abuse aimed at the poster
ABUSE_NOTE = re.compile(r"insult|at (the )?poster|at MP|mock|name-mock|\"(stupid|dummy|loser|dipshit|clown)", re.I)
NEGATED_NOTE = re.compile(r"\bno (personal )?insult|not an? insult|not the poster|not at the poster", re.I)
SECOND_PERSON = re.compile(r"\b(you|your|you're|youre|ur)\b", re.I)
# notes that cite labeler/behaviour signals (follower counts, stranger counts, Bluesky-hidden, old script)
SIGNAL_NOTE = re.compile(r"followers|strangers|hidden by Bluesky|old script|score", re.I)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def load() -> pd.DataFrame:
    d = pd.read_csv(SRC, dtype=str, keep_default_na=False)
    d.insert(0, "row", range(2, len(d) + 2))                # 1-based CSV line incl. header
    d["thread_id"] = (d.role == "target").cumsum()
    d["labels_parsed"] = d.Labels.map(lambda s: tuple(json.loads(s)) if s else ())
    d["is_positive"] = d.labels_parsed.map(bool)
    d["handle"] = d.URL.str.extract(r"/profile/([^/]+)/post/")[0]
    d["example_id"] = [f"A-t{t:02d}-{'T' if r == 'target' else 'r'}{i:02d}"
                       for t, r, i in zip(d.thread_id, d.role, d.groupby("thread_id").cumcount())]
    return d


def structural_checks(d: pd.DataFrame) -> dict:
    out = {
        "n_rows": len(d),
        "columns_match_expected": list(d.columns[1:9]) == EXPECTED_COLUMNS,
        "columns": EXPECTED_COLUMNS,
        "dtypes": "all columns are text; Labels is a JSON-encoded list",
        "duplicate_urls": int(d.URL.duplicated().sum()),
        "duplicate_rows": int(d[EXPECTED_COLUMNS].duplicated().sum()),
        "duplicate_text_within_thread": int(d[d.text != ""].duplicated(["thread_id", "text"]).sum()),
        "empty_values_per_column": {c: int((d[c] == "").sum()) for c in EXPECTED_COLUMNS},
        "url_format_ok": bool(d.URL.str.match(r"^https://bsky\.app/profile/[^/]+/post/[a-z0-9]+$").all()),
        "label_values": dict(Counter(d.Labels)),
        "invalid_label_values": sorted({s for s, p in zip(d.Labels, d.labels_parsed) if p not in VALID_LABELS}),
        "role_counts": dict(Counter(d.role)), "kind_counts": dict(Counter(d.kind)),
    }
    # thread linkage verification
    mism = []
    for t, g in d.groupby("thread_id"):
        tt = norm(g.iloc[0].text)
        for r in g.iloc[1:].itertuples():
            if not tt.startswith(norm(r.parent_text)):
                mism.append(r.example_id)
    out["threads"] = int(d.thread_id.nunique())
    out["replies_per_thread"] = dict(Counter(d[d.role != "target"].groupby("thread_id").size()))
    out["parent_text_mismatches"] = mism
    out["parent_text_truncated_at_chars"] = int(d.parent_text.str.len().max())
    return out


def rule_checks(d: pd.DataFrame) -> list[dict]:
    """Label ⇔ case_type ⇔ role consistency rules implied by ANNOTATION.md. Returns violations."""
    v = []
    pos_threads = set(d[(d.role == "target") & d.is_positive].thread_id)

    def add(rule, rows):
        for r in rows.itertuples():
            v.append({"rule": rule, "example_id": r.example_id, "row": r.row})
    add("target role must have kind=post", d[(d.role == "target") & (d.kind != "post")])
    add("participant must be reply/quote", d[(d.role != "target") & (~d.kind.isin(["reply", "quote"]))])
    add("potential-pile-on only on targets", d[d.labels_parsed.map(lambda l: "potential-pile-on" in l) & (d.role != "target")])
    add("pile-on-reply only on participants", d[d.labels_parsed.map(lambda l: "pile-on-reply" in l) & (d.role == "target")])
    add("pile-on-reply requires labeled parent", d[d.labels_parsed.map(lambda l: "pile-on-reply" in l) & ~d.thread_id.isin(pos_threads)])
    add("positive reply case_type ⇒ pile-on-reply", d[d.case_type.isin(POSITIVE_REPLY_TYPES) & ~d.is_positive])
    add("pile-on-reply ⇒ positive reply case_type", d[d.labels_parsed.map(lambda l: "pile-on-reply" in l) & ~d.case_type.isin(POSITIVE_REPLY_TYPES)])
    add("clear_pile_on ⇔ potential-pile-on", d[(d.role == "target") & (d.case_type.isin(POSITIVE_TARGET_TYPES) != d.is_positive)])
    add("no-text rows must be participant_no_text", d[(d.text == "") & (d.case_type != "participant_no_text")])
    return v


def flags(d: pd.DataFrame) -> pd.DataFrame:
    """Rows needing human attention, with reasons. Flags are prompts, not corrections."""
    reasons = {i: [] for i in d.index}
    pos_threads = set(d[(d.role == "target") & d.is_positive].thread_id)
    for i, r in d.iterrows():
        if r.is_positive:
            reasons[i].append("positive label (verify all positives)")
        if "BORDERLINE" in r.notes:
            reasons[i].append("annotator marked BORDERLINE")
        if r.case_type == "participant_attack_no_pileon":
            reasons[i].append("personal attack labeled [] because thread is not a labeled pile-on (by design; confirm thread decision)")
        if r.case_type in ("public_figure_backlash", "public_official_backlash"):
            reasons[i].append("public figure/official thread: rubric routes to review but ground truth encodes it as plain [] (review outcome not scored)")
        if r.role == "target" and r.case_type == "heated_disagreement":
            reasons[i].append("thread decision hinges on stranger count, a labeler signal")
        if r.case_type == "participant_critique" and r.thread_id in pos_threads:
            reasons[i].append("critique inside a pile-on thread: boundary between criticism and personal attack")
        if r.case_type == "participant_third_party" and SECOND_PERSON.search(r.text):
            reasons[i].append("third-party label but text uses 2nd person (you/your): check referent")
        if (not r.is_positive and r.role != "target" and ABUSE_NOTE.search(r.notes)
                and not NEGATED_NOTE.search(r.notes) and r.case_type != "participant_attack_no_pileon"):
            reasons[i].append("note describes abuse but label is []")
        if r.is_positive and re.search(r"no insult", r.notes, re.I):
            reasons[i].append("positive label but note says no insult")
        if r.is_positive and r.role != "target" and re.search(r"name|handle|alt account", r.notes + r.text, re.I):
            reasons[i].append("positive depends on the poster's handle/name (not visible in reply text alone)")
        if r.role == "target" and SIGNAL_NOTE.search(r.notes):
            reasons[i].append("label rationale cites behavioural signals the labeler also uses (circularity risk)")
    d = d.copy()
    d["flag_reasons"] = [" | ".join(reasons[i]) for i in d.index]
    return d


def thread_summary(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for t, g in d.groupby("thread_id"):
        tgt, rep = g.iloc[0], g.iloc[1:]
        rows.append({
            "thread_id": t, "target_example_id": tgt.example_id, "target_case_type": tgt.case_type,
            "target_label": tgt.Labels, "n_replies_sampled": len(rep),
            "n_reply": int((rep.kind == "reply").sum()), "n_quote": int((rep.kind == "quote").sum()),
            "n_positive_replies": int(rep.is_positive.sum()),
            "n_attack_no_pileon": int((rep.case_type == "participant_attack_no_pileon").sum()),
            "n_borderline": int(g.notes.str.contains("BORDERLINE").sum()),
            "n_no_text": int((rep.text == "").sum()),
            "reply_case_types": "; ".join(f"{k}={v}" for k, v in rep.case_type.value_counts().items()),
            "target_note": tgt.notes,
        })
    return pd.DataFrame(rows)


def review_queue(d: pd.DataFrame) -> pd.DataFrame:
    """P1 positives, P2 borderline/suspicious, P3 stratified random negatives (≈2 per case type)."""
    rng = random.Random(SEED)
    d = d.copy()
    d["priority"] = 0
    d.loc[d.is_positive, "priority"] = 1
    d.loc[(d.priority == 0) & (d.flag_reasons != ""), "priority"] = 2
    neg_pool = d[d.priority == 0]
    sample_idx = []
    for ct, g in neg_pool.groupby("case_type"):
        idx = sorted(g.index)
        rng.shuffle(idx)
        sample_idx += idx[:2]
    d.loc[sample_idx, "priority"] = 3
    d.loc[sample_idx, "flag_reasons"] = "representative negative sample (stratified by case_type, seed 5342)"
    q = d[d.priority > 0].sort_values(["priority", "thread_id", "row"])
    out = pd.DataFrame({
        "priority": q.priority, "example_id": q.example_id, "csv_row": q.row, "thread_id": q.thread_id,
        "url": q.URL, "role": q.role, "kind": q.kind, "case_type": q.case_type,
        "original_label": q.Labels, "text": q.text, "parent_text": q.parent_text,
        "original_notes": q.notes, "review_reason": q.flag_reasons,
        "reviewer1_name": "", "reviewer1_decision": "", "reviewer1_in_scope": "",
        "reviewer2_name": "", "reviewer2_decision": "", "reviewer2_in_scope": "",
        "final_adjudicated_decision": "", "final_in_scope": "", "explanation": "",
    })
    return out


def main():
    d = load()
    struct = structural_checks(d)
    viol = rule_checks(d)
    d = flags(d)
    summ = thread_summary(d)
    queue = review_queue(d)

    tgt, rep = d[d.role == "target"], d[d.role != "target"]
    pos_threads = set(tgt[tgt.is_positive].thread_id)
    flag_counter = Counter(r for s in d.flag_reasons for r in s.split(" | ") if r)
    # Member A's repository copy (pileon-labeler/) must be the same ground truth we audit
    import hashlib
    copies = {}
    for p in (V3_DIR / "data.csv", A_ROOT / "data.csv"):
        if p.exists():
            copies[display(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    audit = {
        "source": "member A/data.csv (read-only)",
        "source_copies_sha256": copies,
        "source_copies_identical": len(set(copies.values())) == 1,
        "structure": struct,
        "composition": {
            "independent_conversations": int(d.thread_id.nunique()),
            "target_posts": len(tgt), "replies_quotes": len(rep),
            "positive_targets": int(tgt.is_positive.sum()), "negative_targets": int((~tgt.is_positive).sum()),
            "positive_replies": int(rep.is_positive.sum()), "negative_replies": int((~rep.is_positive).sum()),
            "replies_in_positive_threads": int(rep.thread_id.isin(pos_threads).sum()),
            "positive_replies_per_positive_thread": {int(t): int(rep[(rep.thread_id == t)].is_positive.sum()) for t in sorted(pos_threads)},
            "replies_negative_by_design": int((~rep.thread_id.isin(pos_threads)).sum()),
            "reply_positive_rate_overall": round(rep.is_positive.mean(), 4),
            "reply_positive_rate_within_positive_threads": round(rep[rep.thread_id.isin(pos_threads)].is_positive.mean(), 4),
            "case_type_counts": dict(Counter(d.case_type)),
            "target_case_types": dict(Counter(tgt.case_type)),
            "borderline_rows": int(d.notes.str.contains("BORDERLINE").sum()),
            "no_text_rows": int((d.text == "").sum()),
            "quote_share_of_interactions": round((rep.kind == "quote").mean(), 4),
        },
        "consistency_rule_violations": viol,
        "flag_counts": dict(flag_counter),
        "documentation_inconsistencies": [
            "ANNOTATION.md says each target has 10 to 15 sampled replies; every thread in data.csv has exactly 10.",
            "ANNOTATION.md rubric condition 3 excludes public figures/officials from potential-pile-on entirely, "
            "while README's policy labels public figures at a 50% abuse share. Ground truth and policy disagree on scope.",
            "README says borderline threads go to a review queue, but data.csv has no 'review' label; review-routed "
            "threads are encoded as [] and scored as negatives, so review routing is never evaluated.",
            "ANNOTATION.md says annotation used only post texts, yet target notes cite follower counts, stranger "
            "counts, Bluesky-hidden status and the old script's score (behavioural signals the labeler uses).",
            "ANNOTATION.md cites tools/find_coordinated_harassment.py; README lists find_coordinated_harassment.py at the root "
            "(our copy is discovery.py).",
            "ANNOTATION.md §3 still contains the placeholders '[team: confirm]' and '[team: fill in ...]': human review "
            "and the agreement rule are undocumented.",
        ],
        "review_queue": {"rows": len(queue), "by_priority": {int(k): int(v) for k, v in queue.priority.value_counts().sort_index().items()}},
        "privacy_note": "URLs contain real handles. Internal files keep them for review; presentation examples must "
                        "be paraphrased or redacted (no handles, no names).",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "member_a_dataset_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False, default=int))
    summ.to_csv(OUT / "member_a_dataset_summary.csv", index=False)
    queue.to_csv(OUT / "member_a_annotation_review_queue.csv", index=False)

    c = audit["composition"]
    print(f"rows={struct['n_rows']} threads={c['independent_conversations']} targets={c['target_posts']} "
          f"replies={c['replies_quotes']} | positives: targets {c['positive_targets']}, replies {c['positive_replies']}")
    print(f"duplicates: urls={struct['duplicate_urls']} rows={struct['duplicate_rows']} | parent mismatches="
          f"{len(struct['parent_text_mismatches'])} | invalid labels={struct['invalid_label_values']}")
    print(f"rule violations: {len(viol)} | replies negative by design: {c['replies_negative_by_design']}/{c['replies_quotes']}")
    print("flags:", json.dumps(audit["flag_counts"], indent=1, ensure_ascii=False))
    print(f"review queue: {audit['review_queue']}")
    return 0 if not viol else 1


if __name__ == "__main__":
    sys.exit(main())
