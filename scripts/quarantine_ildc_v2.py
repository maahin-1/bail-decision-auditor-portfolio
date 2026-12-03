"""Versioned unified table with ILDC bail targets quarantined (spec 2026-11-12, section B).

  python scripts/quarantine_ildc_v2.py

Reads data/processed/unified_cases.csv (unchanged) and the raw ILDC file; writes data/processed/unified_cases.targets_v2.csv
and artifacts/targets_v2.json (count differences). Never overwrites. A later reviewer file is applied with
bail_auditor.ingestion.target_status.apply_adjudications.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.audit.config import AuditConfig  # noqa: E402
from bail_auditor.audit.eligibility import classify_eligibility  # noqa: E402
from bail_auditor.ingestion.target_status import add_target_status, target_diff  # noqa: E402

SRC = ROOT / "data" / "processed" / "unified_cases.csv"
RAW = ROOT / "data" / "raw" / "ildc_single.csv"
OUT = ROOT / "data" / "processed" / "unified_cases.targets_v2.csv"
REPORT = ROOT / "artifacts" / "targets_v2.json"


def main() -> int:
    if OUT.exists() or REPORT.exists():
        print("REFUSED: outputs already exist, not overwritten", file=sys.stderr)
        return 2
    old = pd.read_csv(SRC)
    new = add_target_status(old, pd.read_csv(RAW, usecols=["name", "label"]))
    diff = target_diff(old, new)
    cfg = AuditConfig()
    before = classify_eligibility(old, cfg)
    after = classify_eligibility(new, cfg)
    diff["audit_eligible_before"] = int(before["eligible"].sum())
    diff["audit_eligible_after"] = int(after["eligible"].sum())
    diff["audit_eligibility_unchanged"] = bool((before["eligible"] == after["eligible"]).all())
    new.to_csv(OUT, index=False, lineterminator="\n")
    REPORT.write_text(json.dumps(diff, indent=2), encoding="utf-8")
    print(json.dumps(diff, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
