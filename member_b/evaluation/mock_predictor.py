"""
MOCK predictor, used ONLY to verify the evaluation and benchmark pipelines end to end
before Member A's labeler exists. Its outputs are deterministic pseudo-random values
derived from a hash of the scenario id. They carry NO information about pile-ons.

Results produced with it are written under a run name starting with "MOCK_" and must
never be reported as labeler performance.

It deliberately exercises the edge paths: ~10% "review" (abstain), ~5% None (missing
prediction) and an artificial per-post delay so latency measurement has something to measure.
"""
from __future__ import annotations

import hashlib
import time

MOCK_WATERMARK = "MOCK - not a real labeler result"


def mock_predict(scenario: dict, delay_per_post_s: float = 0.0002):
    time.sleep(delay_per_post_s * len(scenario["posts"]))     # simulate work proportional to size
    h = int(hashlib.sha256(scenario["scenario_id"].encode()).hexdigest(), 16) % 100
    if h < 5:
        return None                                             # -> missing prediction
    if h < 15:
        return {"label": "review", "score": 0.5}
    return {"label": "pile_on" if h < 55 else "not_pile_on", "score": h / 100}
