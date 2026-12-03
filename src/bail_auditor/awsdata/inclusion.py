"""Which orders enter an analysis once cancellation status is three-state (spec 2026-11-12, section D). Frozen before regeneration.

- `cancellation_screened` (primary): only orders whose cancellation status is false. A cancellation cue in the heading excludes
  the order; so does an unreadable heading (unknown). Described as "no cancellation cue detected in the heading; proceeding type not
  otherwise verified", never as verified merits bail.
- `includes_unknown` (sensitivity): the primary population plus orders whose status is unknown. Orders with a cancellation cue
  stay out. The two populations are different populations; every report states both counts.
"""
import pandas as pd

from ..audit.config import AuditConfig
from ..audit.eligibility import classify_eligibility

SCREENED, INCLUDES_UNKNOWN = "cancellation_screened", "includes_unknown"
POLICIES = {
    SCREENED: "Orders with no cancellation cue detected in the heading of page 1. Orders with a cancellation cue, and orders whose heading could not be read, are left out. The proceeding type is not otherwise verified.",
    INCLUDES_UNKNOWN: "The screened orders plus orders whose heading could not be read (cancellation status unknown). Orders with a cancellation cue are still left out. A different population from the screened one.",
}
CFG = AuditConfig(eligible_sources=("aws_hc",))


def eligible_orders(frame: pd.DataFrame, policy: str = SCREENED, cfg: AuditConfig = CFG) -> tuple[pd.DataFrame, dict]:
    """(eligible rows of an audit frame, population record). The record lists the policy, counts and every exclusion reason."""
    if policy not in POLICIES:
        raise ValueError(f"unknown inclusion policy {policy!r}; use one of {sorted(POLICIES)}")
    if "bail_cancellation_case" not in frame:
        raise ValueError("the frame has no bail_cancellation_case column")
    unknown = frame["bail_cancellation_case"].isna().to_numpy()
    work = frame
    if policy == INCLUDES_UNKNOWN:
        work = frame.assign(bail_cancellation_case=frame["bail_cancellation_case"].fillna(False).astype(bool))   # admitted on purpose, counted below
    verdict = classify_eligibility(work, cfg)
    keep = verdict["eligible"].to_numpy()
    reasons = verdict["exclusion_reason"].value_counts()
    record = {
        "policy": policy, "description": POLICIES[policy], "orders_in_frame": int(len(frame)), "eligible": int(keep.sum()),
        "unknown_status_in_frame": int(unknown.sum()), "unknown_status_admitted": int((unknown & keep).sum()),
        "excluded": {str(k): int(v) for k, v in reasons.items() if k != ""},
    }
    return frame[keep].copy(), record
