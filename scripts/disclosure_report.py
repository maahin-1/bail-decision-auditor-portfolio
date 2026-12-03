"""Print what the built dashboard data files disclose, inspected together (spec 2026-11-11, step 5).

  python scripts/disclosure_report.py [--data dashboard/public/data]

Reads bundle.json and orders.json from the data folder and prints aggregate counts only: how many groups the precedent
orders file lists, how many are under 30 and under its own page minimum, and how many groups "Cases like this" does not
publish but the orders file lists. Exit code 1 if the stated scope does not match what is released.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.dashboard.active import load_active_json  # noqa: E402
from bail_auditor.dashboard.disclosure import check_disclosure, disclosure_report  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "dashboard" / "public" / "data")
    args = parser.parse_args(argv)
    bundle = load_active_json(args.data, "bundle")           # verifies the active release's files first
    orders = load_active_json(args.data, "orders")
    report = disclosure_report(bundle, orders)
    problems = check_disclosure(report)
    print(json.dumps({**report, "problems": problems}, indent=2))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
