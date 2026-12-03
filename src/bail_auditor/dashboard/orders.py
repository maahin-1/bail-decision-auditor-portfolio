"""The precedent-orders file: one row per audit-eligible order, as a pointer into the open AWS bucket.

Row = [court, category, bail type, outcome, year, month, IPC section numbers, order path], the first four as
indexes into small dictionaries. No party or judge names, titles, bench names or free text. The order path is the
bucket key of the public PDF; its file name contains the case number, which is stated on the page, never displayed.
Sexual-offence orders (which include POCSO) keep their row for the counts but carry an empty path: no link is given.
"""
import re

import pandas as pd

from ..awsdata.auditframe import _region
from ..awsdata.categories import crime_category, parse_sections
from ..awsdata.listing import BASE
from ..awsdata.slim import pdf_key

MIN_CELL = 5
WITHHELD_LINK_CATEGORIES = ("Sexual Offense",)    # the row counts, but carries no link: such orders can identify a complainant
BAIL_TYPES = ("Regular", "Anticipatory")
OUTCOMES = ("granted", "denied")
_KEY = re.compile(r"^data/pdf/year=\d{4}/court=\d+_\d+/bench=[a-z0-9_]+/[A-Za-z0-9_.\-]+\.pdf$")
_SECTIONS = re.compile(r"^[0-9A-Z;]*$")


class OrdersError(Exception):
    """The orders file has a bad row; nothing is written."""


def build_orders(features: pd.DataFrame, links: pd.DataFrame) -> dict:
    """Rows for the orders that are in the primary population (spec 2026-11-12, D): cancellation status false.

    A features table without cancellation_status is refused, so an unread proceeding type is never listed as a merits order.
    """
    if "cancellation_status" not in features.columns:
        raise OrdersError("the features table has no cancellation_status column; it is not the current generation")
    features = features[features["cancellation_status"] == "false"]
    merged = features.drop(columns=["bench"], errors="ignore").merge(links[["cnr", "decided", "part_year", "court_code", "bench", "pdf_link"]],
                            on=["cnr", "decided"], how="inner").drop_duplicates(["cnr", "decided"])
    merged = merged.assign(category=merged["sections"].map(lambda s: crime_category(s) or ""),
                           bail=merged["bail_type"].map({"regular": "Regular", "anticipatory": "Anticipatory"}))
    merged = merged[(merged["category"] != "") & merged["bail"].notna()].sort_values(["decided", "cnr"], ascending=[False, True])
    courts = sorted({_region(c) for c in merged["court"]})
    categories = sorted(set(merged["category"]))
    rows = []
    for r in merged.itertuples(index=False):
        ipc = ";".join(n for act, n in parse_sections(r.sections) if act == "IPC")
        rows.append([
            courts.index(_region(r.court)), categories.index(r.category), BAIL_TYPES.index(r.bail),
            OUTCOMES.index(r.mapped), int(r.decided.year), int(r.decided.month), ipc,
            "" if r.category in WITHHELD_LINK_CATEGORIES else pdf_key(r.part_year, r.court_code, r.bench, r.pdf_link),
        ])
    doc = {"base_url": BASE, "min_cell": MIN_CELL,
           "dicts": {"courts": courts, "categories": categories, "bail_types": list(BAIL_TYPES), "outcomes": list(OUTCOMES)},
           "rows": rows}
    check_orders(doc)
    return doc


def check_orders(doc: dict) -> None:
    d = doc["dicts"]
    sizes = (len(d["courts"]), len(d["categories"]), len(d["bail_types"]), len(d["outcomes"]))
    for i, row in enumerate(doc["rows"]):
        if len(row) != 8:
            raise OrdersError(f"row {i}: {len(row)} fields, expected 8")
        for value, size in zip(row[:4], sizes):
            if not isinstance(value, int) or not 0 <= value < size:
                raise OrdersError(f"row {i}: index {value!r} out of range")
        year, month, sections, key = row[4:]
        if not (isinstance(year, int) and 2000 <= year <= 2100 and isinstance(month, int) and 1 <= month <= 12):
            raise OrdersError(f"row {i}: bad date")
        if not isinstance(sections, str) or not _SECTIONS.match(sections):
            raise OrdersError(f"row {i}: sections must be numbers only")
        if d["categories"][row[1]] in WITHHELD_LINK_CATEGORIES:
            if key != "":
                raise OrdersError(f"row {i}: a link must not be carried for this offense type")
        elif not isinstance(key, str) or not _KEY.match(key):
            raise OrdersError(f"row {i}: order path is not a bucket key")


def orders_summary(doc: dict) -> dict:
    return {"n": len(doc["rows"]), "min_cell": doc["min_cell"], "base_url": doc["base_url"], "dicts": doc["dicts"]}


def apply_bail_type(features: pd.DataFrame, typed: pd.DataFrame, column: str) -> pd.DataFrame:
    """Replace bail type with the text-based one for the orders in `typed`; drop those it could not type.

    Used for courts whose case-type prefix mixes regular and anticipatory bail (Kerala). Orders not in `typed`
    keep their prefix-based type.
    """
    merged = features.merge(typed[["cnr", "decided", column]], on=["cnr", "decided"], how="left", indicator=True)
    covered = merged["_merge"] == "both"
    merged.loc[covered, "bail_type"] = merged.loc[covered, column]
    merged = merged[~(covered & merged[column].isna())]
    return merged.drop(columns=[column, "_merge"]).reset_index(drop=True)
