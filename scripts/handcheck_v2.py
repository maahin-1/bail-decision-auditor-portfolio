"""Hand check of outcome labels (plan Task 6).

  python scripts/handcheck_v2.py make   [--courts ...] [--per-class 60]   write blind sheets and keys
  python scripts/handcheck_v2.py score  [--courts ...]                    score the filled sheets

Sheets show only the end of each order, drawn from the orders the audit uses (crime category found,
regular or anticipatory bail). Fill the human_label column with granted, denied or unclear. Files go
under artifacts/awsdata/handcheck/ (gitignored); they contain order text, so do not share or upload them.
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.handcheck import draw_sample, make_files, score_sheets  # noqa: E402

TEXT = ROOT / "artifacts" / "awsdata" / "model_text_v2.parquet"
OUT = ROOT / "artifacts" / "awsdata" / "handcheck"
DEFAULT_COURTS = ["Allahabad High Court", "High Court of Kerala", "High Court of Uttarakhand"]


def _files(courts):
    slug = lambda c: "".join(ch if ch.isalnum() else "_" for ch in c.lower()).strip("_")
    return {c: {"sheet": OUT / f"sheet_{slug(c)}.csv", "key": OUT / f"key_{slug(c)}.csv"} for c in courts}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["make", "score"])
    parser.add_argument("--courts", nargs="+", default=DEFAULT_COURTS)
    parser.add_argument("--per-class", type=int, default=60)
    args = parser.parse_args(argv)
    if args.command == "make":
        table = pd.read_parquet(TEXT, columns=["court", "bail_type", "crime_category", "label", "tail"])
        table = table[table["court"].isin(args.courts) & (table["crime_category"] != "none")
                      & table["bail_type"].isin(["regular", "anticipatory"]) & (table["tail"] != "")]
        if existing := [p for f in _files(args.courts).values() for p in f.values() if p.exists()]:
            print("REFUSED: sheets already exist (delete them first to redraw):", *map(str, existing), sep="\n  ", file=sys.stderr)
            return 2
        files = make_files(draw_sample(table, args.per_class, seed=7), OUT)
        for court, f in files.items():
            print(f"{court}: {len(pd.read_csv(f['sheet']))} items -> {f['sheet']}")
        return 0
    result = score_sheets(_files(args.courts))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
