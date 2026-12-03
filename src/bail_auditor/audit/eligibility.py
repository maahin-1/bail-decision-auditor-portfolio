import numpy as np
import pandas as pd

from ..ingestion.schema import VALID_OUTCOMES

EXCLUSION_REASONS = (
    "not_bail1200",
    "bail_cancellation_case",
    "bail_cancellation_unknown",
    "bail_type_not_regular_or_anticipatory",
    "missing_crime_type",
    "missing_region",
    "invalid_outcome",
)


def _is_null(value) -> bool:
    return value is None or value is pd.NA or (isinstance(value, float) and np.isnan(value))


def _blank(value) -> bool:
    return _is_null(value) or not str(value).strip()


def _as_bool(value):
    """True/False/None from a bool, nullable bool or its CSV string form."""
    if _is_null(value):
        return None
    if isinstance(value, str):
        lowered = value.strip().lower()
        return True if lowered == "true" else False if lowered == "false" else None
    return bool(value)


def _reason(row, cfg) -> str:
    if row["source_dataset"] not in cfg.eligible_sources:
        return "not_bail1200"
    cancelled = _as_bool(row["bail_cancellation_case"])
    if cancelled is True:
        return "bail_cancellation_case"
    if cancelled is None:
        return "bail_cancellation_unknown"
    if _blank(row["bail_type"]) or str(row["bail_type"]).strip() not in cfg.eligible_bail_types:
        return "bail_type_not_regular_or_anticipatory"
    if _blank(row["crime_type"]):
        return "missing_crime_type"
    if _blank(row["region"]):
        return "missing_region"
    if row["outcome"] not in VALID_OUTCOMES:
        return "invalid_outcome"
    return ""


def classify_eligibility(df, cfg) -> pd.DataFrame:
    """One verdict per case; the first matching reason wins so nothing is dropped silently."""
    reasons = [_reason(row, cfg) for _, row in df.iterrows()]
    return pd.DataFrame(
        {
            "case_id": df["case_id"].to_numpy(),
            "exclusion_reason": reasons,
            "eligible": [r == "" for r in reasons],
        }
    )


def exclusion_summary(elig) -> dict:
    counts = elig["exclusion_reason"].value_counts()
    unknown = set(counts.index) - set(EXCLUSION_REASONS) - {""}
    excluded = {r: int(counts.get(r, 0)) for r in EXCLUSION_REASONS}
    total, eligible = int(len(elig)), int(elig["eligible"].sum())
    if unknown or eligible + sum(excluded.values()) != total:
        raise ValueError(f"exclusion accounting broken: unknown={sorted(unknown)} total={total}")
    return {"total": total, "eligible": eligible, "excluded": excluded}
