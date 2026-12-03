"""Precedent-lookup cells (PRD FR-7, design spec 2026-10-18 section 5).

A cell is a (offense category, court, custody band, primary IPC section) combination, each of the last three
optionally "any". Only cells with at least MIN_CELL decided cases are produced; a smaller combination is simply
absent, so the bundle holds no number, count or case for it. Case rows carry exactly four fields.
"""
import math
import re

import pandas as pd

from ..audit.config import AuditConfig
from ..audit.ipc import AUXILIARY as AUDIT_AUXILIARY

MIN_CELL = AuditConfig().min_group_cases      # the FR-4 minimum cell size (5)
ANY = "*"
SEPARATOR = "|"
BANDS = ("under_6m", "6_12m", "over_12m", "not_recorded")
REQUIRED = ("case_id", "crime_type", "court", "offense_sections", "outcome", "decision_year",
            "custody_duration_available", "custody_duration_days")
OUTCOMES = {"bail_granted": "granted", "bail_denied": "denied"}
AUXILIARY_SECTIONS = set(AUDIT_AUXILIARY) | {"35", "120A"}   # joint-liability, attempt and abetment sections: the audit's list plus two more
_SECTION = re.compile(r"^(\d+[A-Za-z]*)(?:\s+IPC)?$")


def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple:
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= k <= n:
        raise ValueError("k must be between 0 and n")
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def custody_band(available, days) -> str:
    if pd.isna(available) or not available or pd.isna(days):
        return "not_recorded"
    if days < 183:
        return "under_6m"
    return "6_12m" if days <= 365 else "over_12m"


def primary_section(offense_sections):
    """First listed IPC section that is a substantive offence (not a joint-liability, attempt or procedural one)."""
    if not isinstance(offense_sections, str):
        return None
    for token in offense_sections.split(";"):
        match = _SECTION.match(token.strip())
        if match and match.group(1).upper() not in AUXILIARY_SECTIONS:
            return match.group(1).upper()
    return None


def cell_key(category, court, band, section) -> str:
    return SEPARATOR.join((category, court, band, section))


def _year(value):
    return None if pd.isna(value) else int(value)


def _suppress_small_leftovers(cells: dict, min_cell: int) -> None:
    """Secondary suppression along the custody-band axis.

    If the all-bands cell holds r cases that sit in no shown band cell and 0 < r < min_cell, subtracting the shown
    bands from the all-bands figure would give the size (and the members) of a band below the minimum. The smallest
    shown band of that group is withheld too, so the leftover is at least min_cell.
    """
    families = {}
    for key in cells:
        category, court, band, section = key.split(SEPARATOR)
        families.setdefault((category, court, section), {})[band] = key
    for members in families.values():
        parent = members.get(ANY)
        children = {band: key for band, key in members.items() if band != ANY}
        if parent is None or not children:
            continue
        covered = set().union(*(cells[key]["idx"] for key in children.values()))
        leftover = len(set(cells[parent]["idx"]) - covered)
        if 0 < leftover < min_cell:
            smallest = min(children, key=lambda band: (cells[children[band]]["n"], band))
            del cells[children[smallest]]


def build_lookup(unified: pd.DataFrame, min_cell: int = MIN_CELL) -> dict:
    missing = [c for c in REQUIRED if c not in unified.columns]
    if missing:
        raise ValueError(f"unified table is missing columns: {missing}")
    if not set(unified["outcome"].dropna()) <= set(OUTCOMES):
        raise ValueError(f"unexpected outcome values: {sorted(set(unified['outcome'].dropna()) - set(OUTCOMES))}")
    placeable = unified["crime_type"].notna() & unified["court"].notna() & unified["outcome"].notna()
    df = unified[placeable].copy()
    if any(SEPARATOR in str(v) or str(v) == ANY for col in ("crime_type", "court") for v in df[col].unique()):
        raise ValueError(f"a category or court name contains the key separator {SEPARATOR!r} or equals {ANY!r}")

    df = df.sort_values(["crime_type", "court", "case_id"]).reset_index(drop=True)
    df["band"] = [custody_band(a, d) for a, d in zip(df["custody_duration_available"], df["custody_duration_days"])]
    df["section"] = [primary_section(s) for s in df["offense_sections"]]

    groups = {}
    for i, row in enumerate(df.itertuples(index=False)):
        sections = (ANY, row.section) if isinstance(row.section, str) else (ANY,)
        for court in (ANY, row.court):
            for band in (ANY, row.band):
                for section in sections:
                    groups.setdefault(cell_key(row.crime_type, court, band, section), []).append(i)

    cells, used = {}, set()
    for key in sorted(groups):
        idx = groups[key]
        if len(idx) < min_cell:
            continue
        grants = int(sum(df.at[i, "outcome"] == "bail_granted" for i in idx))
        low, high = wilson_interval(grants, len(idx))
        cells[key] = {"n": len(idx), "grants": grants, "low": round(low, 4), "high": round(high, 4), "idx": idx}
    _suppress_small_leftovers(cells, min_cell)
    for cell in cells.values():
        used.update(cell["idx"])

    order = sorted(used)
    remap = {old: new for new, old in enumerate(order)}
    # A case's court is shown only when its (category, court) group meets the minimum; otherwise the court is
    # withheld, so filtering a longer list by court cannot recover the size of a group below the minimum.
    visible = {(k.split(SEPARATOR)[0], k.split(SEPARATOR)[1]) for k in cells
               if k.split(SEPARATOR)[2:] == [ANY, ANY] and k.split(SEPARATOR)[1] != ANY}
    cases = [{"id": df.at[i, "case_id"],
              "court": df.at[i, "court"] if (df.at[i, "crime_type"], df.at[i, "court"]) in visible else None,
              "year": _year(df.at[i, "decision_year"]), "outcome": OUTCOMES[df.at[i, "outcome"]]} for i in order]
    for cell in cells.values():
        cell["idx"] = [remap[i] for i in cell["idx"]]
    return {"min_cell": min_cell, "any": ANY, "separator": SEPARATOR, "bands": list(BANDS), "cases": cases,
            "cells": cells, "n_decided": int(unified["outcome"].notna().sum()), "n_placed": int(placeable.sum())}
