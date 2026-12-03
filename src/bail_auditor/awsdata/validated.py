"""Feature tables for the courts whose outcome labels were model-read (spec amendments 2026-10-27 and 2026-10-28).

Takes the sampled features of all courts and, for the courts whose case type mixes regular and anticipatory bail (Kerala,
Himachal Pradesh), swaps in the text-based bail type of rule A (strict: unknown orders are dropped) or rule B (lenient).
No order text is held; counts and structured fields only.
"""
import pandas as pd

from ..dashboard.orders import apply_bail_type

COURTS3 = ("Allahabad High Court", "High Court of Kerala", "High Court of Uttarakhand")
COURTS8 = ("Allahabad High Court", "Bombay High Court", "Gauhati High Court", "High Court of Himachal Pradesh",
           "High Court of Jharkhand", "High Court of Kerala", "High Court of Uttarakhand", "Orissa High Court")


def build_validated(features: pd.DataFrame, retyped: pd.DataFrame, courts, rule) -> pd.DataFrame:
    """rule None keeps the court-typed bail type; "A" or "B" applies the text-based type to the orders in `retyped`."""
    out = features[features["court"].isin(courts)]
    if rule is None:
        return out.reset_index(drop=True)
    if rule not in ("A", "B"):
        raise ValueError(f"rule must be None, 'A' or 'B', not {rule!r}")
    return apply_bail_type(out, retyped, f"bail_type_{rule.lower()}")
