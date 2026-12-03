"""Attach extraction and cancellation status to every features table the current dashboard uses (spec 2026-11-12, A, C, D).

  python scripts/features_status_v1.py

Reads proceeding_status_v1.parquet (scripts/proceeding_status_v1.py) and the parser2 tables, and writes new versioned tables
(`..._parser2_status1...`) with extraction_status, section_parser, reread_status, sections_mismatch, cancellation_status and
cancellation_basis. Every row is kept. Also writes features_status_v1.json: per-court status counts, and for each table the
eligible counts under the earlier assumption (every order a merits application), the primary population and the
includes-unknown population, with the exclusion reasons, so count differences are explained, not just shown. Earlier tables
are never touched and outputs are never overwritten. No order text is stored.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.auditframe import _region, build_audit_frame_v2  # noqa: E402
from bail_auditor.awsdata.extraction import apply_status  # noqa: E402
from bail_auditor.awsdata.inclusion import INCLUDES_UNKNOWN, SCREENED, eligible_orders  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"
TABLES = {
    "features_v2_parser2.parquet": "features_v2_parser2_status1.parquet",
    "features_v2_validated8_parser2_ruleA.parquet": "features_v2_validated8_parser2_status1_ruleA.parquet",
    "features_v2_validated8_parser2_ruleB.parquet": "features_v2_validated8_parser2_status1_ruleB.parquet",
    "features_v2_validated5_parser2_ruleA.parquet": "features_v2_validated5_parser2_status1_ruleA.parquet",
    "features_v2_validated5_parser2_ruleB.parquet": "features_v2_validated5_parser2_status1_ruleB.parquet",
    "features_v2_validated4_parser2_ruleA.parquet": "features_v2_validated4_parser2_status1_ruleA.parquet",
    "features_v2_validated4_parser2_ruleB.parquet": "features_v2_validated4_parser2_status1_ruleB.parquet",
}
FAILED_STATUSES = ("download_missing", "pdf_unreadable", "no_text", "processing_error")
OUT_JSON = AW / "features_status_v1.json"


def per_court(frame: pd.DataFrame) -> dict:
    return {_region(c): int(n) for c, n in frame.groupby("court").size().items()}


def populations(table: pd.DataFrame) -> dict:
    legacy_frame = build_audit_frame_v2(table.drop(columns=["cancellation_status"]), legacy_assumed_false=True)
    legacy, legacy_record = eligible_orders(legacy_frame, SCREENED)
    frame = build_audit_frame_v2(table)
    screened, screened_record = eligible_orders(frame, SCREENED)
    wide, wide_record = eligible_orders(frame, INCLUDES_UNKNOWN)
    # the frame is sorted court/decided/cnr, so align the extraction status to it the same way
    ordered = table.sort_values(["court", "decided", "cnr"], kind="stable").reset_index(drop=True)
    legacy_keep = ordered.loc[legacy.index]
    return {
        "earlier_assumption_all_merits": {"eligible": legacy_record["eligible"], "by_court": per_court(legacy)},
        SCREENED: {"eligible": screened_record["eligible"], "by_court": per_court(screened), "excluded": screened_record["excluded"]},
        INCLUDES_UNKNOWN: {"eligible": wide_record["eligible"], "by_court": per_court(wide), "unknown_admitted": wide_record["unknown_status_admitted"],
                           "excluded": wide_record["excluded"]},
        "earlier_eligible_now_excluded_by_policy": int(legacy_record["eligible"] - screened_record["eligible"]),
        "earlier_eligible_with_failed_extraction": int(legacy_keep["extraction_status"].isin(FAILED_STATUSES).sum()),
        "earlier_eligible_by_cancellation_status": {k: int(v) for k, v in legacy_keep["cancellation_status"].value_counts().items()},
    }


def main() -> int:
    outputs = [AW / o for o in TABLES.values()]
    existing = [o.name for o in outputs if o.exists()] + ([OUT_JSON.name] if OUT_JSON.exists() else [])
    if existing:
        print(f"REFUSED: outputs already exist, not overwritten: {existing}", file=sys.stderr)
        return 2
    status = pd.read_parquet(AW / "proceeding_status_v1.parquet")
    summary = {"status_file_rows": int(len(status)), "tables": {}}
    for source, target in TABLES.items():
        table = pd.read_parquet(AW / source)
        out, funnel = apply_status(table, status)
        out.to_parquet(AW / target, index=False)
        entry = {"rows": int(len(out)), "status_by_court": funnel, "populations": populations(out),
                 "rows_without_sections_before_and_after": {"before": int((out["sections_old"].fillna("") == "").sum()), "after": int((out["sections"].fillna("") == "").sum())}}
        summary["tables"][target] = entry
        pops = entry["populations"]
        print(target, len(out), "earlier", pops["earlier_assumption_all_merits"]["eligible"], "screened", pops[SCREENED]["eligible"],
              "includes_unknown", pops[INCLUDES_UNKNOWN]["eligible"], flush=True)
    OUT_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
