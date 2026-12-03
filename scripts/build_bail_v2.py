"""Slim the downloaded AWS metadata and print aggregate bail counts and the outcome vocabulary.

Prints counts only: court x year bail matters and the distinct (court, disposal_nature) values with counts.
No names, titles or case numbers are printed or written.
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.bail import bail_type  # noqa: E402
from bail_auditor.awsdata.slim import build_slim  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT / "data" / "raw" / "aws_hc" / "metadata")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "aws_hc")
    args = parser.parse_args(argv)
    manifest = build_slim(args.raw, args.out)
    frames = [pd.read_parquet(args.out / f"slim_{y}.parquet") for y in manifest["years"]]
    table = pd.concat(frames, ignore_index=True)
    table["bail_type"] = [bail_type(c, p) for c, p in zip(table["court"], table["prefix"])]
    bail = table[table["bail_type"].notna()]
    print(f"all rows {len(table):,}; tier A bail rows {len(bail):,}")
    print(bail.pivot_table(index="court", columns="year", values="cnr", aggfunc="count", fill_value=0).to_string())
    print(bail.groupby(["court", "disposal_nature"]).size().rename("n").reset_index().sort_values(["court", "n"], ascending=[True, False]).to_string(index=False))
    bail.to_parquet(args.out / "bail_tier_a.parquet", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
