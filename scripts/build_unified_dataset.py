"""Builds the unified bail-case dataset from downloaded raw sources.

Usage:
    python scripts/build_unified_dataset.py
"""
import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.ingestion.unify import build_unified_dataset  # noqa: E402

DEFAULT_ILDC_CSV = (
    Path(__file__).resolve().parent.parent / "data" / "raw" / "ildc_single.csv"
)
DEFAULT_BAIL1200_CSV = (
    Path(__file__).resolve().parent.parent
    / "data" / "raw" / "indian_bail_judgments.csv"
)
DEFAULT_OUTPUT = (
    Path(__file__).resolve().parent.parent / "data" / "processed" / "unified_cases.csv"
)


def main(ildc_csv_path: str, bail1200_csv_path: str, output_path: str):
    df = build_unified_dataset(ildc_csv_path, bail1200_csv_path)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    logging.getLogger(__name__).info("Wrote %d unified cases to %s", len(df), output_path)
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ildc-csv", default=str(DEFAULT_ILDC_CSV))
    parser.add_argument("--bail1200-csv", default=str(DEFAULT_BAIL1200_CSV))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    main(args.ildc_csv, args.bail1200_csv, args.output)
