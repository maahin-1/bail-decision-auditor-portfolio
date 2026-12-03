"""Apply a reread of the offence-section field to a features table (spec 2026-11-11, parser2 current generation).

Only the `sections` column is replaced, and only for orders whose reread produced a value. The old value is kept in
`sections_old`. Orders that were not reread keep their old sections and are counted, never dropped.
"""
import pandas as pd

from .categories import crime_category

KEYS = ["cnr", "decided", "bench"]


class ResectionError(Exception):
    """The reread would change the number of orders, or a join key is not unique."""


def apply_new_sections(table: pd.DataFrame, new: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """`new` has KEYS plus `new_sections` (None or NaN when the order was not reread). Returns (table, per-court counts)."""
    if new.duplicated(KEYS).any():
        raise ResectionError("the reread table has more than one row for an order key")
    merged = table.merge(new[KEYS + ["new_sections"]], on=KEYS, how="left")
    if len(merged) != len(table):
        raise ResectionError(f"the join changed the number of orders ({len(table)} to {len(merged)})")
    reread = merged["new_sections"].notna()
    old = merged["sections"].fillna("")
    sections = merged["new_sections"].where(reread, old)
    had = old.map(lambda s: crime_category(s) is not None)
    has = sections.map(lambda s: crime_category(s) is not None)
    out = merged.drop(columns=["new_sections"]).assign(sections_old=old, sections=sections)
    per_court = {}
    flags = out.assign(had=had, has=has, reread=reread)
    for court, part in flags.groupby("court"):
        per_court[str(court)] = {
            "orders": int(len(part)), "reread": int(part["reread"].sum()), "not_reread": int((~part["reread"]).sum()),
            "category_before": float(part["had"].mean()), "category_after": float(part["has"].mean()),
            "gained": int((part["has"] & ~part["had"]).sum()), "lost": int((part["had"] & ~part["has"]).sum()),
        }
    return out, per_court
