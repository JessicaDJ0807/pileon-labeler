"""
Where Member A's files live. Works in both layouts:

  standalone (Member B's working folder)       inside Member A's repo (member_b/ subfolder)
    <root>/pileon-labeler/   (v4 repo)            <repo>/                  (v4 repo = parent)
    <root>/member A/         (v3 hand-off)        <repo>/member_b/inputs/member_a_v3/

Override with PILEON_LABELER_DIR and MEMBER_A_V3_DIR. The REAL data.csv (handles, reply text) is
never committed: it is shared privately and copied to <repo>/data.csv, as Member A's README says.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _labeler_dir() -> Path:
    if os.environ.get("PILEON_LABELER_DIR"):
        return Path(os.environ["PILEON_LABELER_DIR"]).resolve()
    for cand in (ROOT / "pileon-labeler", ROOT.parent):
        if (cand / "policy_proposal_labeler.py").exists():
            return cand
    return ROOT / "pileon-labeler"


def _v3_dir() -> Path:
    if os.environ.get("MEMBER_A_V3_DIR"):
        return Path(os.environ["MEMBER_A_V3_DIR"]).resolve()
    for cand in (ROOT / "member A", ROOT / "inputs" / "member_a_v3"):
        if cand.exists():
            return cand
    return ROOT / "member A"


A_ROOT = _labeler_dir()
V3_DIR = _v3_dir()
V3_METRICS = V3_DIR / "metrics.json"
# both copies are byte-identical; prefer the v3 copy when present
REAL_DATA = next((p for p in (V3_DIR / "data.csv", A_ROOT / "data.csv") if p.exists()), A_ROOT / "data.csv")


def display(path: Path) -> str:
    """Stable, layout-independent name for a Member A file (used in output JSON)."""
    path = Path(path).resolve()
    # v3 first: inside the repo its folder is also under the repo root
    for base, label in ((V3_DIR, "member A/"), (A_ROOT, "pileon-labeler/")):
        try:
            return label + str(path.relative_to(base.resolve()))
        except ValueError:
            pass
    return path.name
