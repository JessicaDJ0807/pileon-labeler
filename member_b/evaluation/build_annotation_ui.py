"""
Build a local, offline annotation page for each reviewer sheet (no server, no network, nothing uploaded).

    python evaluation/make_reviewer_sheets.py      # first: the blind sheets
    python evaluation/build_annotation_ui.py       # then: one HTML page per sheet in results/review/

Open e.g. results/review/real_reviewer1_annotator.html in a browser. Progress autosaves in that browser;
"Export CSV" downloads a file in exactly the sheet's format (same name), ready for merge_reviews.py.

The page embeds only what the blind sheet shows, plus label-free context: for real data, the other sampled
replies in the same thread; for synthetic data, the scenario card. No drafted labels, case types, notes or
model predictions. Real-data pages hold real Bluesky text: they are named real_* (gitignored) and stay private.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
REVIEW = ROOT / "results" / "review"
CARDS = ROOT / "datasets" / "annotations" / "scenario_cards.md"

RULES = [
    "A pile-on = multiple out-of-network accounts (3 or more) collectively attacking or mocking ONE identifiable "
    "person within a short time. One or two hostile people is not a pile-on.",
    "Never a pile-on reply, however rude: criticism of what was said, insults aimed at someone else, support, "
    "jokes between friends, answers to a question.",
    "Pile-on reply: inside a pile-on, insults or mocks the poster, including lol / 🤡 / ratio / 'this you?' dunks "
    "and jokes about the poster's name or handle.",
    "Public figures: anger at public conduct or policy is criticism. Pile-on only if personal attacks (looks, "
    "identity, family, intelligence) clearly dominate; mixed policy anger + insults → uncertain.",
    "Small swarms count: 3–9 accounts can be a pile-on. Don't adjust labels to any detector's thresholds.",
    "Unsure? Choose uncertain and write why. Decide the TARGET post first: reply labels depend on it.",
]

SCHEMES = {
    "real": [
        {"col": "decision", "label": "Decision", "keys": "123",
         "target": ["potential-pile-on", "none", "uncertain"], "reply": ["pile-on-reply", "none", "uncertain"]},
        {"col": "in_scope", "label": "In scope?", "keys": "456", "all": ["yes", "no", "unsure"]},
    ],
    "synthetic": [
        {"col": "pile_on", "label": "Pile-on?", "keys": "123", "all": ["Yes", "No", "Uncertain"]},
        {"col": "recommended_action", "label": "Action", "keys": "456", "all": ["label", "review", "no_label"]},
        {"col": "in_scope", "label": "In scope?", "keys": "789", "all": ["yes", "no", "unsure"]},
    ],
}


def parse_cards() -> dict:
    """scenario id -> list of {type, time, author, rel, text}; cards are label-free by construction."""
    out, cur = {}, None
    line_re = re.compile(r"^- `(\w+)\s*` (.+?) \*\*(.+?)\*\*(?: \[(.+?)\])?: ?(.*)$")   # time may be "unknown date ??:??"
    for line in CARDS.read_text().splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            out[cur] = []
        elif cur and (m := line_re.match(line)):
            out[cur].append({"type": m[1], "time": m[2], "author": m[3], "rel": m[4] or "", "text": m[5]})
        elif cur and out[cur] and line.strip():
            out[cur][-1]["text"] += "\n" + line          # continuation of a multi-line post
    return out


def real_context(items: pd.DataFrame) -> dict:
    """thread -> all sampled posts of that thread (text only), for context."""
    from audit_member_a_data import load
    d = load()
    d["thread"] = d.thread_id.map(lambda t: f"t{int(t):02d}")
    ctx = {}
    for t in items.thread.unique():
        g = d[d.thread == t]
        ctx[t] = [{"id": r.example_id, "role": "TARGET" if r.role == "target" else r.kind, "text": r.text,
                   "url": r.URL} for r in g.itertuples()]
    return ctx


def build(sheet_path: Path):
    kind = "real" if sheet_path.name.startswith("real_") else "synthetic"
    sheet = pd.read_csv(sheet_path, dtype=str, keep_default_na=False)
    sug_path = REVIEW / f"{kind}_ai_suggestions.json"
    suggestions = json.loads(sug_path.read_text())["items"] if sug_path.exists() else {}
    agree_path = REVIEW / f"{kind}_model_agreement.csv"
    agreement = {}
    if agree_path.exists():   # difficulty flag only: how 4 blind models agreed, never their votes
        a = pd.read_csv(agree_path, dtype=str, keep_default_na=False)
        agreement = dict(zip(a.item_id, a.agreement))
    cols = list(sheet.columns) + (["ai_suggested", "kept_ai_suggestion"] if suggestions else [])
    payload = {"sheet": sheet_path.name, "kind": kind, "columns": cols,
               "rows": sheet.to_dict("records"), "schemes": SCHEMES[kind], "rules": RULES,
               "suggestions": suggestions, "agreement": agreement}
    if kind == "real":
        payload["context"] = real_context(sheet)
    else:
        cards = parse_cards()
        payload["context"] = {sid: cards.get(sid, []) for sid in sheet.item_id}
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    out = REVIEW / sheet_path.name.replace(".csv", "_annotator.html")
    out.write_text(TEMPLATE.replace("__DATA__", data).replace("__TITLE__", sheet_path.stem))
    return out


def main():
    sheets = sorted(REVIEW.glob("*_reviewer[12].csv"))
    if not sheets:
        raise SystemExit("no sheets in results/review/: run evaluation/make_reviewer_sheets.py first")
    for s in sheets:
        print("wrote", build(s).relative_to(ROOT))


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:">
<title>Annotate · __TITLE__</title>
<style>
:root{--bg:#f6f5f1;--panel:#fff;--ink:#14213d;--body:#3d4757;--muted:#6b7482;--line:#e3e1da;--blue:#1f64b8;--blue-soft:#e4eefb;
--orange:#c4501a;--orange-soft:#fdeadf;--green:#1d7a52;--green-soft:#e1f3ea;--hl:#fff7d6}
@media (prefers-color-scheme:dark){:root{--bg:#12161f;--panel:#1b2130;--ink:#eef1f6;--body:#c9d1de;--muted:#8d97a8;--line:#2c3446;
--blue:#7fb2f0;--blue-soft:#1f3150;--orange:#f39a6b;--orange-soft:#3d2a22;--green:#6fd0a2;--green-soft:#1d3a2e;--hl:#3a3420}}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Arial,sans-serif;background:var(--bg);color:var(--body)}
header{display:flex;align-items:center;gap:16px;padding:12px 20px;background:var(--panel);border-bottom:1px solid var(--line);position:sticky;top:0;z-index:2}
header h1{font-size:16px;margin:0;color:var(--ink)}.prog{flex:1;display:flex;align-items:center;gap:10px}
.bar{flex:1;height:8px;border-radius:4px;background:var(--line);overflow:hidden;max-width:420px}.bar>div{height:100%;background:var(--green);width:0}
button{font:inherit;border:1px solid var(--line);background:var(--panel);color:var(--ink);border-radius:8px;padding:7px 12px;cursor:pointer}
button:hover{border-color:var(--blue)}button.primary{background:var(--blue);border-color:var(--blue);color:#fff}
.wrap{display:grid;grid-template-columns:260px 1fr 300px;gap:16px;padding:16px 20px;align-items:start}
nav,.card,aside{background:var(--panel);border:1px solid var(--line);border-radius:12px}
nav{padding:8px;max-height:calc(100vh - 90px);overflow:auto;position:sticky;top:70px}
nav .grp{font-size:12px;color:var(--muted);margin:10px 6px 4px;text-transform:uppercase;letter-spacing:.06em}
nav a{display:flex;gap:8px;align-items:center;padding:5px 8px;border-radius:6px;color:var(--body);text-decoration:none;font-size:13px;cursor:pointer}
nav a.cur{background:var(--blue-soft);color:var(--ink);font-weight:600}nav a .dot{width:9px;height:9px;border-radius:50%;border:1.5px solid var(--muted);flex:none}
nav a.done .dot{background:var(--green);border-color:var(--green)}nav a.part .dot{background:var(--hl);border-color:var(--orange)}
.card{padding:20px 24px}.meta{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:12px;font-size:13px}
.pill{padding:2px 10px;border-radius:999px;background:var(--line);color:var(--ink);font-weight:600}.pill.t{background:var(--orange-soft);color:var(--orange)}
.post{border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:8px 0;white-space:pre-wrap;word-wrap:break-word}
.post.focus{border:2px solid var(--blue);background:var(--blue-soft);color:var(--ink);font-size:17px}
.post .who{font-size:12px;color:var(--muted);margin-bottom:4px;white-space:normal}.lbl{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;margin-top:14px}
.q{margin-top:18px}.q h3{margin:0 0 8px;font-size:14px;color:var(--ink)}.opts{display:flex;gap:8px;flex-wrap:wrap}
.opts button{min-width:120px;text-align:left}.opts button kbd{font:11px ui-monospace,monospace;color:var(--muted);margin-right:6px;border:1px solid var(--line);border-radius:4px;padding:0 4px}
.opts button.sel{background:var(--ink);color:var(--panel);border-color:var(--ink)}.opts button.sel kbd{color:var(--panel);border-color:var(--panel)}
textarea{width:100%;font:inherit;border:1px solid var(--line);border-radius:8px;padding:8px;background:var(--panel);color:var(--ink);min-height:60px}
.nav2{display:flex;justify-content:space-between;margin-top:18px}details{margin-top:14px}summary{cursor:pointer;color:var(--blue);font-size:13px}
aside{padding:14px 16px;position:sticky;top:70px;font-size:13px}aside h2{font-size:14px;margin:0 0 8px;color:var(--ink)}aside li{margin-bottom:8px}
.keys{color:var(--muted);font-size:12px;margin-top:10px;line-height:1.7}a.ext{color:var(--blue)}
.sug{border:1px dashed var(--blue);background:var(--blue-soft);border-radius:10px;padding:10px 14px;margin-top:16px;font-size:14px;color:var(--ink)}
.sug.diff{border-color:var(--orange);background:var(--orange-soft)}.sugh{font-weight:600;margin-bottom:4px}.sugw{color:var(--orange);font-weight:600;margin-top:6px}.sug button{margin-top:8px}
.pill.ag-split{background:var(--orange-soft);color:var(--orange)}.pill.ag-majority{background:var(--hl);color:var(--ink)}.pill.ag-unanimous{background:var(--green-soft);color:var(--green)}
.warn{background:var(--orange-soft);color:var(--orange);border-radius:8px;padding:8px 10px;font-size:13px;margin-top:10px;display:none}
@media (max-width:1100px){.wrap{grid-template-columns:200px 1fr}aside{display:none}}
</style></head><body>
<header><h1 id="title"></h1><div class="prog"><div class="bar"><div id="barfill"></div></div><span id="progtxt"></span></div>
<button id="exp" class="primary">Export CSV</button></header>
<div class="wrap"><nav id="nav"></nav><main><div class="card" id="card"></div><div class="warn" id="warn"></div></main>
<aside><h2>Rubric</h2><ul id="rules"></ul><div class="keys">Keys: <b>1–9</b> choose · <b>→ / Enter</b> next · <b>←</b> previous · <b>A</b> accept AI suggestion · <b>N</b> jump to next unfinished · <b>/</b> note</div></aside></div>
<script id="data" type="application/json">__DATA__</script>
<script>
"use strict";
const D = JSON.parse(document.getElementById("data").textContent);
const KEY = "annot:" + D.sheet;
const rows = D.rows;
const saved = JSON.parse(localStorage.getItem(KEY) || "{}");
for (const r of rows) Object.assign(r, saved[r.item_id] || {});
let i = Math.max(0, rows.findIndex(r => !done(r)));
const el = (t, cls, txt) => { const e = document.createElement(t); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; };
function opts(s, r) { return s.all || (r.role === "TARGET" ? s.target : s.reply); }
function done(r) { return D.schemes.every(s => r[s.col]); }
function part(r) { return !done(r) && (D.schemes.some(s => r[s.col]) || r.note); }
function save() { const o = {}; for (const r of rows) { const v = {}; for (const s of D.schemes) v[s.col] = r[s.col] || ""; v.note = r.note || ""; o[r.item_id] = v; } localStorage.setItem(KEY, JSON.stringify(o)); }
function label(r) { return D.kind === "real" ? (r.role === "TARGET" ? "TARGET " + r.item_id : r.item_id) : r.item_id; }
document.getElementById("title").textContent = "Annotate · " + D.sheet;
for (const t of D.rules) document.getElementById("rules").appendChild(el("li", null, t));
function renderNav() {
  const nav = document.getElementById("nav"); nav.replaceChildren(); let grp = null;
  rows.forEach((r, k) => {
    const g = D.kind === "real" ? "thread " + r.thread : "scenarios";
    if (g !== grp) { nav.appendChild(el("div", "grp", g)); grp = g; }
    const a = el("a", (k === i ? "cur " : "") + (done(r) ? "done" : part(r) ? "part" : ""));
    a.appendChild(el("span", "dot")); a.appendChild(el("span", null, label(r))); a.onclick = () => go(k); nav.appendChild(a);
  });
  const n = rows.filter(done).length;
  document.getElementById("barfill").style.width = (100 * n / rows.length) + "%";
  document.getElementById("progtxt").textContent = n + " / " + rows.length + " done";
  const cur = nav.querySelector(".cur"); if (cur) cur.scrollIntoView({block: "nearest"});
}
function post(text, who, focus) { const p = el("div", "post" + (focus ? " focus" : "")); if (who) p.appendChild(el("div", "who", who)); p.appendChild(document.createTextNode(text || "(no text: image or link only; open the post)")); return p; }
function renderCard() {
  const r = rows[i], c = document.getElementById("card"); c.replaceChildren();
  const m = el("div", "meta");
  m.appendChild(el("span", "pill" + (r.role === "TARGET" ? " t" : ""), D.kind === "real" ? r.role : "scenario"));
  m.appendChild(el("span", null, label(r) + "  ·  item " + (i + 1) + " of " + rows.length));
  const ag = D.agreement[r.item_id];
  if (ag) m.appendChild(el("span", "pill ag-" + ag, ag === "unanimous" ? "4 blind models agreed" : ag === "majority" ? "4 blind models: 3 vs 1" : "4 blind models split: hard case"));
  if (r.url) { const a = el("a", "ext", "open on Bluesky ↗"); a.href = r.url; a.target = "_blank"; a.rel = "noopener noreferrer"; m.appendChild(a); }
  c.appendChild(m);
  if (D.kind === "real") {
    if (r.role !== "TARGET") { c.appendChild(el("div", "lbl", "Replying to / quoting (the target post)")); c.appendChild(post(r.replying_to_text, null, false)); }
    c.appendChild(el("div", "lbl", r.role === "TARGET" ? "Target post: is it being piled on?" : "This " + r.kind + ": does it attack or mock the poster inside a pile-on?"));
    c.appendChild(post(r.text, null, true));
    const ctx = (D.context[r.thread] || []).filter(p => p.id !== r.item_id && p.role !== "TARGET");
    const det = el("details"); if (r.role === "TARGET") det.open = true;
    det.appendChild(el("summary", null, "Other sampled replies in this thread (" + ctx.length + "), for context"));
    for (const p of ctx) det.appendChild(post(p.text, p.role + " · " + p.id, false));
    c.appendChild(det);
  } else {
    c.appendChild(el("div", "lbl", "Scenario " + r.item_id + " (" + r.n_posts + " posts). TARGET = the person who posted the root"));
    for (const p of (D.context[r.item_id] || [])) c.appendChild(post(p.text, p.type + " · " + p.time + " · " + p.author + (p.rel ? " [" + p.rel + "]" : ""), p.author === "TARGET"));
  }
  const sg = D.suggestions[r.item_id];
  if (sg) {
    const box = el("div", "sug" + (sg.differs_from_draft ? " diff" : ""));
    box.appendChild(el("div", "sugh", "AI suggestion (a second opinion, not ground truth): " + D.schemes.map(s => sg[s.col]).join(" · ")));
    box.appendChild(el("div", null, sg.reason));
    if (sg.differs_from_draft) box.appendChild(el("div", "sugw", "⚠ This suggestion differs from the original AI draft label. Look closely and decide for yourself."));
    const ab = el("button", null, "Accept suggestion (A)"); ab.onclick = accept; box.appendChild(ab);
    c.appendChild(box);
  }
  for (const s of D.schemes) {
    const q = el("div", "q"); q.appendChild(el("h3", null, s.label)); const o = el("div", "opts");
    opts(s, r).forEach((v, k) => { const b = el("button", r[s.col] === v ? "sel" : ""); b.appendChild(el("kbd", null, s.keys[k])); b.appendChild(document.createTextNode(v)); b.onclick = () => setv(s.col, v); o.appendChild(b); });
    q.appendChild(o); c.appendChild(q);
  }
  const q = el("div", "q"); q.appendChild(el("h3", null, "Note (why; required for uncertain)"));
  const ta = el("textarea"); ta.id = "note"; ta.value = r.note || ""; ta.oninput = () => { r.note = ta.value; save(); renderNav(); }; q.appendChild(ta); c.appendChild(q);
  const n2 = el("div", "nav2"); const pb = el("button", null, "← Previous"); pb.onclick = () => go(i - 1);
  const nb = el("button", "primary", "Next →"); nb.onclick = () => go(i + 1); n2.append(pb, nb); c.appendChild(n2);
  const unc = D.schemes.some(s => /uncertain|unsure/i.test(r[s.col] || "")) && !(r.note || "").trim();
  const w = document.getElementById("warn"); w.style.display = unc ? "block" : "none"; w.textContent = "Please add a short note explaining the uncertainty.";
}
function accept() { const r = rows[i], sg = D.suggestions[r.item_id]; if (!sg) return; for (const s of D.schemes) r[s.col] = sg[s.col]; save(); render(); }
function setv(col, v) { const r = rows[i]; r[col] = r[col] === v ? "" : v; save(); render(); }
function go(k) { if (k >= 0 && k < rows.length) { i = k; render(); window.scrollTo(0, 0); } }
function render() { renderNav(); renderCard(); }
document.addEventListener("keydown", e => {
  if (e.target.tagName === "TEXTAREA") { if (e.key === "Escape") e.target.blur(); return; }
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === "ArrowRight" || e.key === "Enter") { go(i + 1); e.preventDefault(); return; }
  if (e.key === "ArrowLeft") { go(i - 1); return; }
  if (e.key === "/") { document.getElementById("note").focus(); e.preventDefault(); return; }
  if (e.key.toLowerCase() === "a") { accept(); return; }
  if (e.key.toLowerCase() === "n") { const k = rows.findIndex((r, j) => j > i && !done(r)); go(k >= 0 ? k : rows.findIndex(r => !done(r))); return; }
  for (const s of D.schemes) { const k = s.keys.indexOf(e.key); if (k >= 0) { const o = opts(s, rows[i]); if (o[k]) setv(s.col, o[k]); return; } }
});
function csvCell(v) { v = v == null ? "" : String(v); return /[",\n\r]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }
document.getElementById("exp").onclick = () => {
  const blank = rows.filter(r => !done(r)).length;
  if (blank && !confirm(blank + " item(s) are not finished. The merge script will refuse blanks. Export anyway (to continue later)?")) return;
  for (const r of rows) { const sg = D.suggestions[r.item_id]; if (sg) { const m = D.schemes[0].col; r.ai_suggested = sg[m]; r.kept_ai_suggestion = D.schemes.every(s => r[s.col] === sg[s.col]) ? "yes" : (r[m] ? "no" : ""); } }
  const lines = [D.columns.join(",")].concat(rows.map(r => D.columns.map(c => csvCell(r[c])).join(",")));
  const blob = new Blob(["﻿" + lines.join("\r\n") + "\r\n"], {type: "text/csv;charset=utf-8"});
  const a = el("a"); a.href = URL.createObjectURL(blob); a.download = D.sheet; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
render();
</script></body></html>
"""

if __name__ == "__main__":
    main()
