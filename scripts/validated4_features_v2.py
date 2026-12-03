"""Feature tables for the four-court comparison (spec amendment 2026-11-02, step d).

Allahabad, Kerala and Uttarakhand come unchanged from the three-court tables (Kerala typed by rule B or rule A); Jharkhand
comes from features_v2_jharkhand_rr.parquet (recorded plus rule-recovered orders). Writes features_v2_validated4_rule{A,B}.parquet.
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
AW = ROOT / "artifacts" / "awsdata"


def main() -> int:
    jh = pd.read_parquet(AW / "features_v2_jharkhand_rr.parquet")
    for rule in ("A", "B"):
        base = pd.read_parquet(AW / f"features_v2_validated3_rule{rule}.parquet")
        if (base["court"] == "High Court of Jharkhand").any():
            print("REFUSED: the three-court table already holds Jharkhand", file=sys.stderr)
            return 2
        out = pd.concat([base.assign(rule_recovered=False), jh], ignore_index=True)
        out.to_parquet(AW / f"features_v2_validated4_rule{rule}.parquet", index=False)
        print(rule, out.groupby("court").size().to_dict(), "rule-recovered:", int(out["rule_recovered"].sum()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
