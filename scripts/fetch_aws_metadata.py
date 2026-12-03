"""Download AWS Open Data High Court metadata (parquet) for a range of years into data/raw/aws_hc/metadata."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.fetch import fetch_year  # noqa: E402


def parse_years(text: str) -> list[int]:
    start, _, end = text.partition("-")
    return list(range(int(start), int(end or start) + 1))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--years", required=True, help="e.g. 2023 or 2020-2025")
    parser.add_argument("--dest", type=Path, default=ROOT / "data" / "raw" / "aws_hc" / "metadata")
    args = parser.parse_args(argv)
    for year in parse_years(args.years):
        files = fetch_year(year, args.dest)
        print(f"{year}: {len(files)} files, {sum(f.stat().st_size for f in files) / 1e6:.0f} MB", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
