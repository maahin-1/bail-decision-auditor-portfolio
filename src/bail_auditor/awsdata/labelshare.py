"""Share of each court's regular and anticipatory bail orders that carry an explicit granted or denied outcome.

A court-level count, no case data. It tells a reader how much of a court the comparison can see: the orders
without an explicit outcome ("Disposed Off", withdrawn, blank) are not in any rate.
"""
import pandas as pd

from .auditframe import _region
from .outcome import map_outcome
from .wordingrule import outcome_with_rule


def labelled_share(tier_a: pd.DataFrame, with_rule: bool = False, text_typed_courts=()) -> dict[str, float]:
    """tier_a needs columns court, disposal_nature, bail_type. Keyed by the short court name used in the audit frame.
    with_rule also counts the orders the adopted Jharkhand wording rule labels (2026-11-02 amendment).
    text_typed_courts: courts whose case type cannot give a bail type (Rajasthan); all their orders count."""
    orders = tier_a[tier_a["bail_type"].isin(["regular", "anticipatory"]) | tier_a["court"].isin(list(text_typed_courts))]
    if orders.empty:
        return {}
    outcome = outcome_with_rule(orders) if with_rule else orders["disposal_nature"].map(map_outcome)
    labelled = outcome.isin(["granted", "denied"])
    share = labelled.groupby(orders["court"].map(_region)).mean()
    return {str(name): float(value) for name, value in share.items()}
