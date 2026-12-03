"""Turn the v2 feature table into the frame the Phase 3 audit reads.

Post-hoc and unvalidated: outcome labels come from the court-typed disposal field (hand check pending),
crime type is the frozen section rule, and prior history is unknown. Case numbers never enter the frame.

Cancellation: a features table carrying `cancellation_status` (true / false / unknown, awsdata.proceeding) maps to the frame's
`bail_cancellation_case` as True / False / missing, so an unread order is never taken to be a merits application. A table
without that column is historical; it is refused unless the caller passes `legacy_assumed_false=True`, which keeps the earlier
assumption (every order a merits application, not verified) and must be labelled as assumed wherever its results are shown.
"""
import re

import pandas as pd

from bail_auditor.awsdata.categories import crime_category, parse_sections
from bail_auditor.awsdata.proceeding import as_nullable_bool

REQUIRED = [
    "case_id", "source_dataset", "offense_sections", "court", "outcome", "bail_type", "bail_cancellation_case",
    "crime_type", "prior_cases", "region", "special_laws", "decision_year", "fact_summary",
]
_BAIL_TYPE = {"regular": "Regular", "anticipatory": "Anticipatory", "unspecified": "Unspecified"}
_SPECIAL = {"NDPS": "NDPS Act", "POCSO": "POCSO Act"}


def _region(court: str) -> str:
    name = re.sub(r"(?i)\bhigh court\b|\bof\b|\bfor state of\b", " ", court)
    return re.sub(r"\s+", " ", name).strip()


def _ipc_cell(sections) -> str:
    return ";".join(num for act, num in parse_sections(sections) if act == "IPC")


def _special_laws(sections) -> str:
    laws = sorted({_SPECIAL[act] for act, _ in parse_sections(sections) if act in _SPECIAL})
    return str(laws)


def _cancellation(ordered: pd.DataFrame, legacy: bool):
    if "cancellation_status" in ordered.columns:
        return pd.array([as_nullable_bool(state) for state in ordered["cancellation_status"]], dtype="boolean")
    if legacy:
        return False                                  # the earlier, unverified assumption; callers label results "assumed"
    raise ValueError("the features table has no cancellation_status column; build it with awsdata.extraction.apply_status, "
                     "or pass legacy_assumed_false=True for a historical table and label the result as assumed")


def build_audit_frame_v2(features: pd.DataFrame, *, legacy_assumed_false: bool = False) -> pd.DataFrame:
    ordered = features.sort_values(["court", "decided", "cnr"], kind="stable").reset_index(drop=True)
    return pd.DataFrame({
        "case_id": [f"awshc_{i:06d}" for i in range(len(ordered))],
        "source_dataset": "aws_hc",
        "offense_sections": ordered["sections"].map(_ipc_cell),
        "court": ordered["court"],
        "outcome": ordered["mapped"].map({"granted": "bail_granted", "denied": "bail_denied"}),
        "bail_type": ordered["bail_type"].map(_BAIL_TYPE),
        "bail_cancellation_case": _cancellation(ordered, legacy_assumed_false),
        "crime_type": ordered["sections"].map(lambda s: crime_category(s) or ""),
        "prior_cases": "Unknown",
        "region": ordered["court"].map(_region),
        "special_laws": ordered["sections"].map(_special_laws),
        "decision_year": ordered["year"].astype("Int64"),
        "fact_summary": "",
    })
