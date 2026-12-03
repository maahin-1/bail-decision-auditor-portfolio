"""Offence-section features for the recovered-label orders (spec amendment 2026-10-25), so the court comparison can
be rerun the moment a court passes its hand check.

  python scripts/recovered_features_v2.py extract    read features for the labelled recovered orders of the sheet courts
  python scripts/recovered_features_v2.py combine    court-typed features + recovered features of PASSED courts only

Outputs under artifacts/awsdata/ (gitignored). No order text is stored. Recovered labels are unvalidated until the
hand check passes; `combine` takes only courts whose recovered hand check status is "pass" in score.json.
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.combine import combine, passed_courts  # noqa: E402
from bail_auditor.awsdata.readfeatures import read_features  # noqa: E402
from bail_auditor.awsdata.slim import pdf_key  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"
COURTS = ["Orissa High Court", "Gauhati High Court", "Bombay High Court"]
PDF_DIR = ROOT / "data" / "raw" / "aws_hc" / "pdf_sample"
SCORE = AW / "handcheck_recovered" / "score.json"


def extract() -> int:
    rec = pd.read_parquet(AW / "recovered_v2.parquet", columns=["cnr", "decided", "court", "bail_type", "label"])
    rec = rec[rec["court"].isin(COURTS) & rec["label"].isin(["granted", "denied"])]
    tier = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet",
                           columns=["cnr", "decided", "bench", "year", "pdf_link", "court_code", "part_year"])
    merged = rec.merge(tier, on=["cnr", "decided"], how="inner").drop_duplicates(["cnr", "decided"]).reset_index(drop=True)
    merged["path"] = [str(PDF_DIR / Path(pdf_key(y, c, b, p)).name) for y, c, b, p in zip(merged.part_year, merged.court_code, merged.bench, merged.pdf_link)]
    merged = merged[[Path(p).exists() for p in merged["path"]]].reset_index(drop=True)
    print(f"{len(merged):,} labelled recovered orders on disk; reading...", flush=True)
    with ProcessPoolExecutor(6) as pool:
        feats = list(pool.map(read_features, zip(merged["path"], merged["decided"]), chunksize=20))
    out = pd.concat([merged[["cnr", "court", "bench", "year", "bail_type", "decided"]].assign(mapped=merged["label"]), pd.DataFrame(feats)], axis=1)
    out.to_parquet(AW / "recovered_features_v2.parquet", index=False)
    print("failed to read:", int(out["failed"].sum()), "with sections:", int((out["sections"] != "").sum()))
    print(out.groupby("court").size().to_string())
    return 0


def combine_cmd() -> int:
    if not SCORE.exists():
        print("REFUSED: no score.json yet; run the recovered hand check and `recover_outcomes_v2.py score` first", file=sys.stderr)
        return 2
    passed = passed_courts(json.loads(SCORE.read_text(encoding="utf-8")))
    base = pd.read_parquet(AW / "features_v2.parquet")
    out = combine(base, pd.read_parquet(AW / "recovered_features_v2.parquet"), passed)
    out.to_parquet(AW / "features_v2_combined.parquet", index=False)
    print("passed courts:", passed or "none")
    print(out.groupby(["court", "label_source"]).size().to_string())
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["extract", "combine"])
    args = parser.parse_args(argv)
    return extract() if args.command == "extract" else combine_cmd()


if __name__ == "__main__":
    raise SystemExit(main())
