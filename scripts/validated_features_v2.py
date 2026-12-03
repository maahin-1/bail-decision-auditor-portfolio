"""Build the feature tables for the three-court and eight-court comparisons from features_v2.parquet.

  python scripts/validated_features_v2.py

Writes features_v2_validated3.parquet (court-typed bail type), features_v2_validated{3,8}_rule{A,B}.parquet (Kerala and
Himachal Pradesh typed from the order text by rule A or B, from retyped_bailtype.parquet). The four-court tables are made
by validated4_features_v2.py. Outputs are under artifacts/awsdata/ (gitignored).
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.validated import COURTS3, COURTS8, build_validated  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"


def main() -> int:
    features = pd.read_parquet(AW / "features_v2.parquet")
    retyped = pd.read_parquet(AW / "retyped_bailtype.parquet")
    jobs = [("validated3", COURTS3, None), ("validated3_ruleA", COURTS3, "A"), ("validated3_ruleB", COURTS3, "B"),
            ("validated8_ruleA", COURTS8, "A"), ("validated8_ruleB", COURTS8, "B")]
    for name, courts, rule in jobs:
        out = build_validated(features, retyped, courts, rule)
        out.to_parquet(AW / f"features_v2_{name}.parquet", index=False)
        print(f"{name}: {len(out):,} orders, {out['court'].nunique()} courts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
