"""
Human annotation workflow: blind queues, inter-annotator agreement, adjudication.
Rubric: docs/annotation_guidelines.md

  python src/annotation.py make-queue --annotators alice bob [--real datasets/raw/<run>/real_posts.csv ...]
      -> datasets/annotations/queue_<name>.csv        (scenario-level sheet, per-annotator order)
         datasets/annotations/posts_<name>.csv        (post-level sheet)
         datasets/annotations/scenario_cards.md       (readable threads; NO labels)
  python src/annotation.py agreement --a alice --b bob
      -> prints raw agreement + Cohen's kappa; writes disagreements.csv
  python src/annotation.py adjudicate --a alice --b bob
      -> adjudicated_scenarios.csv / adjudicated_posts.csv using adjudication_log.csv for
         disagreements; then rebuild with `python src/prepare_dataset.py` (it picks them up).

Designer-intended labels, categories and model predictions are NEVER shown in the sheets.
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "evaluation"))
from schema import INTERACTIONS, TERNARY, load_csv  # noqa: E402

ANN = ROOT / "datasets" / "annotations"
POST_SUBSAMPLE = 0.20          # share of interactions whose post-level labels are REQUIRED
SEED = 5342
SCEN_COLS = ["scenario_id", "pile_on", "recommended_action", "category", "confidence", "coordination", "rationale"]
POST_COLS = ["scenario_id", "post_id", "post_level_required", "interaction_type", "author", "timestamp",
             "parent_text", "text", "personal_attack", "directed_at_target", "note"]


def _all_posts(real_files: list[str]) -> pd.DataFrame:
    """Synthetic posts from data.csv plus any real (unlabeled) collections."""
    frames = [load_csv(ROOT / "data.csv")]
    for f in real_files:
        frames.append(load_csv(f))
    return pd.concat(frames, ignore_index=True)


def make_queue(annotators: list[str], real_files: list[str]) -> None:
    posts = _all_posts(real_files)
    ANN.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    inter = posts[posts.interaction_type.isin(INTERACTIONS)]
    required = set(rng.sample(sorted(inter.post_id), k=max(1, int(len(inter) * POST_SUBSAMPLE))))

    # readable cards, with authors renamed per scenario (acct1, acct2…) so names carry no signal
    cards = ["# Scenario cards for annotation", "",
             "Read with docs/annotation_guidelines.md. Labels are intentionally absent.", ""]
    alias_rows = []
    for sid, g in posts.groupby("scenario_id", sort=True):
        target = g.target_id.iloc[0]
        alias = {target: "TARGET"}
        for a in g.author_id:
            if a and a not in alias:
                alias[a] = f"acct{len(alias)}"
        cards += [f"## {sid}", ""]
        for r in g.sort_values(["timestamp", "post_id"]).itertuples():
            who = alias.get(r.author_id, "deleted-account") if r.author_id else "deleted-account"
            ts = r.timestamp[11:16] if r.timestamp else "??:??"
            day = r.timestamp[:10] if r.timestamp else "unknown date"
            text = r.text if r.text else "*(text unavailable / deleted)*"
            rel = "" if r.author_relationship_to_target in ("self", "unknown") else f" [{r.author_relationship_to_target}]"
            cards.append(f"- `{r.interaction_type:7s}` {day} {ts} **{who}**{rel}: {text}")
            alias_rows.append({"scenario_id": sid, "post_id": r.post_id, "author": who})
        cards.append("")
    (ANN / "scenario_cards.md").write_text("\n".join(cards))
    aliases = pd.DataFrame(alias_rows).set_index("post_id")["author"]

    sids = sorted(posts.scenario_id.unique())
    for name in annotators:
        order = sids[:]
        random.Random(f"{SEED}-{name}").shuffle(order)
        sheet = pd.DataFrame({"scenario_id": order})
        for c in SCEN_COLS[1:]:
            sheet[c] = ""
        sheet.to_csv(ANN / f"queue_{name}.csv", index=False)
        ps = inter.copy()
        ps["post_level_required"] = ps.post_id.isin(required).astype(int)
        ps["author"] = ps.post_id.map(aliases)
        ps["personal_attack"] = ps["directed_at_target"] = ps["note"] = ""
        ps["scenario_id"] = pd.Categorical(ps.scenario_id, categories=order, ordered=True)
        ps.sort_values(["scenario_id", "timestamp"])[POST_COLS].to_csv(ANN / f"posts_{name}.csv", index=False)
    print(f"{len(sids)} scenarios, {len(inter)} interactions ({len(required)} require post-level labels) "
          f"-> {ANN.relative_to(ROOT)}/queue_<name>.csv, posts_<name>.csv, scenario_cards.md")


def _load_sheet(name: str) -> pd.DataFrame:
    df = load_csv(ANN / f"queue_{name}.csv")
    df["pile_on"] = df.pile_on.str.strip().str.capitalize()
    return df


def agreement(a: str, b: str) -> dict:
    from metrics import cohen_kappa
    da, db = _load_sheet(a), _load_sheet(b)
    m = da.merge(db, on="scenario_id", suffixes=("_a", "_b"))
    m = m[(m.pile_on_a.isin(TERNARY)) & (m.pile_on_b.isin(TERNARY))]
    if m.empty:
        print("no scenarios labeled by both annotators yet")
        return {}
    la, lb = list(m.pile_on_a), list(m.pile_on_b)
    res = {"n_both": len(m), "raw_agreement": round(sum(x == y for x, y in zip(la, lb)) / len(m), 4),
           "kappa_3class": cohen_kappa(la, lb),
           "kappa_binary_yes_vs_not": cohen_kappa([x == "Yes" for x in la], [x == "Yes" for x in lb])}
    dis = m[m.pile_on_a != m.pile_on_b][["scenario_id", "pile_on_a", "rationale_a", "pile_on_b", "rationale_b"]]
    dis.to_csv(ANN / "disagreements.csv", index=False)
    print(res, f"\n{len(dis)} disagreements -> {(ANN / 'disagreements.csv').relative_to(ROOT)}")
    return res


def adjudicate(a: str, b: str) -> None:
    """Agreement -> Reviewed. Disagreement -> adjudication_log.csv decision, else stays unresolved."""
    da, db = _load_sheet(a), _load_sheet(b)
    m = da.merge(db, on="scenario_id", suffixes=("_a", "_b"))
    log_path = ANN / "adjudication_log.csv"
    log = load_csv(log_path) if log_path.exists() else pd.DataFrame(
        columns=["scenario_id", "final_pile_on", "final_action", "final_category", "adjudicator", "reason"])
    log = log.set_index("scenario_id")
    out, unresolved = [], []
    for r in m.itertuples():
        if r.pile_on_a not in TERNARY or r.pile_on_b not in TERNARY:
            continue
        if r.pile_on_a == r.pile_on_b:
            action = r.recommended_action_a or {"Yes": "label", "No": "no_label", "Uncertain": "review"}[r.pile_on_a]
            out.append({"scenario_id": r.scenario_id, "pile_on": r.pile_on_a, "recommended_action": action,
                        "category": r.category_a or r.category_b,
                        "rationale": r.rationale_a or r.rationale_b, "review_status": "Reviewed",
                        "label_source": "human_adjudicated", "annotator_labels": f"{a}={r.pile_on_a};{b}={r.pile_on_b}"})
        elif r.scenario_id in log.index:
            d = log.loc[r.scenario_id]
            out.append({"scenario_id": r.scenario_id, "pile_on": d.final_pile_on,
                        "category": d.get("final_category", "") or r.category_a or r.category_b,
                        "recommended_action": d.final_action, "rationale": d.reason,
                        "review_status": "Adjudicated", "label_source": "human_adjudicated",
                        "annotator_labels": f"{a}={r.pile_on_a};{b}={r.pile_on_b};adj={d.adjudicator}"})
        else:
            unresolved.append(r.scenario_id)
    pd.DataFrame(out).to_csv(ANN / "adjudicated_scenarios.csv", index=False)
    # post-level: keep only labels both annotators agree on; disagreements -> Uncertain
    pa, pb = load_csv(ANN / f"posts_{a}.csv"), load_csv(ANN / f"posts_{b}.csv")
    pm = pa.merge(pb, on="post_id", suffixes=("_a", "_b"))
    rows = []
    for r in pm.itertuples():
        row = {"post_id": r.post_id}
        for f in ("personal_attack", "directed_at_target"):
            x, y = getattr(r, f + "_a").strip().capitalize(), getattr(r, f + "_b").strip().capitalize()
            row[f] = x if x == y and x in TERNARY else ("Uncertain" if x in TERNARY and y in TERNARY else "")
        if row["personal_attack"] or row["directed_at_target"]:
            rows.append(row)
    pd.DataFrame(rows, columns=["post_id", "personal_attack", "directed_at_target"]).to_csv(
        ANN / "adjudicated_posts.csv", index=False)
    print(f"{len(out)} scenarios finalized; {len(unresolved)} disagreements still need an entry in "
          f"adjudication_log.csv: {unresolved[:10]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("make-queue")
    q.add_argument("--annotators", nargs="+", required=True)
    q.add_argument("--real", nargs="*", default=[], help="real_posts.csv files from collect_data.py")
    for name in ("agreement", "adjudicate"):
        s = sub.add_parser(name)
        s.add_argument("--a", required=True)
        s.add_argument("--b", required=True)
    args = ap.parse_args()
    if args.cmd == "make-queue":
        make_queue(args.annotators, args.real)
    elif args.cmd == "agreement":
        agreement(args.a, args.b)
    else:
        adjudicate(args.a, args.b)


if __name__ == "__main__":
    main()
