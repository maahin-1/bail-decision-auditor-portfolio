"""Group-level wording rule adopted by the 2026-11-02 amendment: in Jharkhand, disposal wording exactly "Bail" is granted.

The rule held on a fresh random sample (150 of 150 read as granted, second reader 20 of 20). It is applied to the
wording as a whole, never to an individual order, and to no other court or wording. Status: rule-recovered,
model-validated (owner-delegated); no human has read these orders.
"""
import pandas as pd

from .outcome import GRANTED, map_outcome

RULE_COURT, RULE_WORDING = "High Court of Jharkhand", "Bail"


def rule_recovered(table: pd.DataFrame) -> pd.Series:
    """True for the orders the rule labels. table needs columns court and disposal_nature."""
    wording = table["disposal_nature"].fillna("").astype(str).str.strip()
    return (table["court"] == RULE_COURT) & (wording == RULE_WORDING)


def outcome_with_rule(table: pd.DataFrame) -> pd.Series:
    """The frozen outcome map, with the rule's orders set to granted."""
    outcome = table["disposal_nature"].map(map_outcome)
    return outcome.mask(rule_recovered(table), GRANTED)
