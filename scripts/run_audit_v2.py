"""Post-hoc Phase 3 audit on the larger AWS High Court table. Labels unvalidated; no headline may be claimed.

Builds the audit frame from artifacts/awsdata/features_v2.parquet and runs the existing audit unchanged
with the pre-registered parameters (only the eligible source is widened). Output: artifacts/awsdata/audit_v2/.
"""
import argparse
import dataclasses
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.audit.config import AuditConfig  # noqa: E402
from bail_auditor.audit.eligibility import classify_eligibility, exclusion_summary  # noqa: E402
from bail_auditor.audit.pipeline import run_audit  # noqa: E402
from bail_auditor.awsdata.auditframe import build_audit_frame_v2  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=ROOT / "artifacts" / "awsdata" / "features_v2.parquet")
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "awsdata" / "audit_v2")
    parser.add_argument("--dry-run", action="store_true", help="only build the frame and print exclusion counts")
    args = parser.parse_args(argv)
    features = pd.read_parquet(args.features)
    legacy = "cancellation_status" not in features.columns
    if legacy:
        print("NOTE: historical features table (no cancellation_status): every order is ASSUMED a merits application, not verified")
    frame = build_audit_frame_v2(features, legacy_assumed_false=legacy)
    cfg = AuditConfig(eligible_sources=("aws_hc",))
    summary = exclusion_summary(classify_eligibility(frame, cfg))
    print("frame", len(frame), "eligible", summary["eligible"], {k: v for k, v in summary["excluded"].items() if v})
    eligible = frame.merge(classify_eligibility(frame, cfg)[["case_id", "eligible"]], on="case_id").query("eligible")
    print(eligible.groupby("region").size().to_string())
    print(eligible.crime_type.value_counts().to_string())
    if args.dry_run:
        return 0
    frame.to_parquet(args.out.parent / "audit_frame_v2.parquet", index=False)
    report = run_audit(frame, cfg, args.out)
    print(report["findings"]["robust"], report["findings"]["sensitive"], report["findings"]["untestable"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
