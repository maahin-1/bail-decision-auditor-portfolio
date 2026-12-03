"""A/B comparisons and diagnostics for the Rajasthan five-court run (spec amendment 2026-11-03).

Reads the saved four-court (rule B) and five-court (rules B and A) standardised results and the five-court feature table,
and writes artifacts/awsdata/ab_rajasthan.json: the two pre-specified A/B comparisons with their flags, each court's share
of sampled orders that pass the offense-section filter with the grant rate before and after the filter, and Rajasthan's
sampled grant rate by decision year. Counts and rates only.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.audit.config import AuditConfig  # noqa: E402
from bail_auditor.audit.eligibility import classify_eligibility  # noqa: E402
from bail_auditor.awsdata.abreport import ab_report  # noqa: E402
from bail_auditor.awsdata.auditframe import build_audit_frame_v2  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"


def _load(name: str) -> dict:
    return json.loads((AW / name / "standardized.json").read_text(encoding="utf-8"))


def _filter_diagnostic(features: pd.DataFrame) -> dict:
    cfg = AuditConfig(eligible_sources=("aws_hc",))
    legacy = "cancellation_status" not in features.columns
    if legacy:
        print("NOTE: historical features table (no cancellation_status): every order is ASSUMED a merits application, not verified")
    frame = build_audit_frame_v2(features, legacy_assumed_false=legacy)
    ok = classify_eligibility(frame, cfg)["eligible"].to_numpy()
    frame = frame.assign(granted=(frame["outcome"] == "bail_granted"), eligible=ok)
    out = {}
    for court, g in frame.groupby("court"):
        kept = g[g["eligible"]]
        out[court] = {"sampled": int(len(g)), "eligible": int(len(kept)), "eligible_share": len(kept) / len(g),
                      "grant_rate_sampled": float(g["granted"].mean()), "grant_rate_eligible": float(kept["granted"].mean())}
    return out


def main() -> int:
    result = ab_report(_load("standardized_v2_validated4_ruleB"), _load("standardized_v2_validated5_ruleB"),
                       _load("standardized_v2_validated5_ruleA"))
    features = pd.read_parquet(AW / "features_v2_validated5_ruleB.parquet")
    result["section_filter"] = _filter_diagnostic(features)
    raj = features[features["court"] == "High Court Of Rajasthan"].copy()
    raj["year"] = pd.to_datetime(raj["decided"]).dt.year
    result["rajasthan_by_year"] = {int(y): {"n": int(len(g)), "grant_rate": float((g["mapped"] == "granted").mean())}
                                   for y, g in raj.groupby("year")}
    (AW / "ab_rajasthan.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
