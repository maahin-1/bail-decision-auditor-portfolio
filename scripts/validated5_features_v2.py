"""Feature tables for the five-court comparison (spec amendment 2026-11-03, step 3).

The four-court tables (Allahabad, Kerala, Uttarakhand, Jharkhand with the adopted wording rule) plus Rajasthan's sampled orders,
typed from the order text by rule A or rule B (retyped_bailtype_rajasthan.parquet; only exists once Rajasthan is
model-validated). Writes features_v2_validated5_rule{A,B}.parquet under artifacts/awsdata/.
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.dashboard.orders import apply_bail_type  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"
RAJASTHAN = "High Court Of Rajasthan"


def main() -> int:
    typed_path = AW / "retyped_bailtype_rajasthan.parquet"
    if not typed_path.exists():
        print("REFUSED: no Rajasthan bail-type file; run `bailtype_v2.py apply-rajasthan` (needs a model-validated label check)", file=sys.stderr)
        return 2
    typed = pd.read_parquet(typed_path)
    raj = pd.read_parquet(AW / "features_v2.parquet")
    raj = raj[raj["court"] == RAJASTHAN].assign(rule_recovered=False)
    for rule in ("A", "B"):
        base = pd.read_parquet(AW / f"features_v2_validated4_rule{rule}.parquet")
        if (base["court"] == RAJASTHAN).any():
            print("REFUSED: the four-court table already holds Rajasthan", file=sys.stderr)
            return 2
        out = pd.concat([base, apply_bail_type(raj, typed, f"bail_type_{rule.lower()}")], ignore_index=True)
        out.to_parquet(AW / f"features_v2_validated5_rule{rule}.parquet", index=False)
        print(rule, out.groupby("court").size().to_dict())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
