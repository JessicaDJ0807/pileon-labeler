"""
Write the synthetic stress-test threads as replayable fixtures + a matching CSV.

    python tests/build_synthetic_fixtures.py
    python test_policy_labeler.py tests/synthetic_data.csv --mode replay \
        --cache-dir tests/fixtures_synthetic --no-nli --out results/synthetic
"""

import csv
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.synthetic import build_scenarios, seed_fixtures  # noqa: E402


def main(cache_dir=ROOT / "tests" / "fixtures_synthetic", csv_path=ROOT / "tests" / "synthetic_data.csv"):
    shutil.rmtree(cache_dir, ignore_errors=True)
    scenarios, rows = build_scenarios()
    seed_fixtures(cache_dir, scenarios)
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["URL", "Labels", "case_type", "notes"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(scenarios)} synthetic threads -> {cache_dir}\n{len(rows)} labeled rows -> {csv_path}")


if __name__ == "__main__":
    main()
