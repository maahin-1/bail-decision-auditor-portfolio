"""The "Cases like this" section of the dashboard bundle (design spec 2026-11-10, amended the same day after review).

Aggregate counts of the four-court comparison regrouped as court x offence group x bail type. Nothing here carries a
case id, a case number, a name or any order text.

The 30-order minimum is a display rule for this section (see disclosure.MIN_CELL_SCOPE): it is not a confidentiality
guarantee for the release, because the orders behind each group are public and listed in the precedent-orders file. Within
this section what is published is chosen so that a withheld group cannot be recovered by subtracting published figures:
- a Regular or Anticipatory cell is published only with at least MIN_CELL orders;
- the Either cell is published only when both of its parts are, so it is their exact sum and reveals nothing new;
- court totals are not published (their difference from the published cells would give a withheld group);
- the strict-rule and recorded-only sub-figures follow the same rule: a part that cannot be shown is replaced by a flag
  with no count, and the Either cell then carries the flag instead of a figure.
"""

import pandas as pd

from ..awsdata.auditframe import _region, build_audit_frame_v2
from ..awsdata.inclusion import SCREENED, eligible_orders
from ..report import constants as C
from .disclosure import MIN_CELL_SCOPE
from .lookup import wilson_interval

MIN_CELL = 30
EITHER = "*"
SEPARATOR = "|"
BAIL_TYPES = ("Regular", "Anticipatory")
COURTS = ("Allahabad", "Jharkhand", "Kerala", "Uttarakhand")
STATUS = ("Outcome labels were read by two model readers on a sample of orders from each court; no human has read these "
          "orders. Status: model-validated (owner-delegated).")
LABEL = ("Post hoc and descriptive. Shares of past decided orders in a group that were recorded as granted. This is not "
         "the chance that any application will succeed, says nothing about a particular matter and is not legal advice.")
CELL_FIELDS = {"n", "grants", "low", "high", "rule_n", "recorded_only", "recorded_small", "strict", "strict_small"}
ZERO = (0, 0, 0, 0, 0)


class SimilarError(Exception):
    """An input is missing columns or holds values the page cannot honestly show."""


def cell_key(court: str, category: str, bail: str) -> str:
    return SEPARATOR.join((court, category, bail))


def _eligible(features: pd.DataFrame) -> pd.DataFrame:
    """The audit frame's eligible orders plus a rule-recovered flag, aligned to the same sort the frame uses."""
    for column in ("court", "decided", "cnr", "rule_recovered", "sections", "mapped", "bail_type", "year"):
        if column not in features.columns:
            raise SimilarError(f"features table is missing column {column!r}")
    ordered = features.sort_values(["court", "decided", "cnr"], kind="stable").reset_index(drop=True)
    frame = build_audit_frame_v2(features)
    frame["rule_recovered"] = ordered["rule_recovered"].fillna(False).astype(bool).to_numpy()
    out, _ = eligible_orders(frame, SCREENED)          # Cases like this uses the primary population (spec 2026-11-12, section D)
    out["court"] = out["court"].map(_region)
    out["granted"] = (out["outcome"] == "bail_granted").astype(int)
    out = out[out["bail_type"].isin(BAIL_TYPES)]
    unknown = sorted(set(out["court"]) - set(COURTS))
    if unknown:
        raise SimilarError(f"courts outside the four validated ones: {unknown}")
    return out


def _counts(df: pd.DataFrame) -> dict:
    """(court, category, bail) -> (n, grants, rule_n, recorded_n, recorded_grants), with the Either cell added."""
    cells = {}
    for part in (df, df.assign(bail_type=EITHER)):
        for (court, category, bail), g in part.groupby(["court", "crime_type", "bail_type"]):
            rec = g[~g["rule_recovered"]]
            cells[(court, category, bail)] = (len(g), int(g["granted"].sum()), int(g["rule_recovered"].sum()),
                                              len(rec), int(rec["granted"].sum()))
    return cells


def court_totals(features: pd.DataFrame) -> dict:
    """Eligible orders and grants per court. For tests only: these are never published (see the module note)."""
    df = _eligible(features)
    return {c: (int((df["court"] == c).sum()), int(df.loc[df["court"] == c, "granted"].sum())) for c in COURTS}


def _strict(main, strict, min_cell):
    """('same' | 'published' | 'small', counts or None) for the strict bail-type rule against the main one."""
    if strict[:2] == main[:2]:
        return "same", None
    if strict[0] >= min_cell:
        return "published", {"n": strict[0], "grants": strict[1]}
    return "small", None


def _rule(counts, min_cell):
    """('none' | 'published' | 'small', (rule_n, recorded_only) or None) for labels from the wording rule."""
    n, grants, rule_n, rec_n, rec_grants = counts
    if rule_n == 0:
        return "none", None
    if rule_n >= min_cell and rec_n >= min_cell:
        return "published", (rule_n, {"n": rec_n, "grants": rec_grants})
    return "small", None


def _cell(counts, strict_part, rule_part):
    n, grants = counts[:2]
    low, high = wilson_interval(grants, n)
    cell = {"n": n, "grants": grants, "low": round(low, 4), "high": round(high, 4)}
    status, strict = strict_part
    if status == "published":
        cell["strict"] = strict
    elif status == "small":
        cell["strict_small"] = True
    status, rule = rule_part
    if status == "published":
        cell["rule_n"], cell["recorded_only"] = rule
    elif status == "small":
        cell["recorded_small"] = True
    return cell


def _combine(parts, either_value, kinds):
    """Status for the Either cell from its two parts: any small part makes it small; otherwise it carries its own figure."""
    states = [p[0] for p in parts]
    if "small" in states:
        return "small", None
    if all(s == kinds[0] for s in states):
        return kinds[0], None
    return "published", either_value


def build_similar(features_b: pd.DataFrame, features_a: pd.DataFrame, standardized: dict, gap_variants: dict | None = None,
                  min_cell: int = MIN_CELL) -> dict:
    main, strict = _eligible(features_b), _eligible(features_a)
    if "table" not in standardized:
        raise SimilarError("standardised result has no table")
    labelled = {row["court"]: row.get("labelled_share") for row in standardized["table"]}
    main_counts, strict_counts = _counts(main), _counts(strict)

    cells = {}
    for court in COURTS:
        for category in sorted(set(main["crime_type"])):
            leaves = {}
            for bail in BAIL_TYPES:
                c = main_counts.get((court, category, bail), ZERO)
                if c[0] >= min_cell:
                    leaves[bail] = (c, _strict(c, strict_counts.get((court, category, bail), ZERO), min_cell), _rule(c, min_cell))
                    cells[(court, category, bail)] = _cell(c, leaves[bail][1], leaves[bail][2])
            if len(leaves) < len(BAIL_TYPES):
                continue                                  # Either is withheld: it would give the missing part by subtraction
            either = main_counts[(court, category, EITHER)]
            strict_either = strict_counts.get((court, category, EITHER), ZERO)
            s_status, s_value = _strict(either, strict_either, min_cell)
            strict_part = _combine([leaves[b][1] for b in BAIL_TYPES], s_value, ("same",))
            if strict_part[0] == "published" and s_status != "published":
                strict_part = ("same", None)              # both parts equal the main figures
            r_status, r_value = _rule(either, min_cell)
            rule_part = _combine([leaves[b][2] for b in BAIL_TYPES], r_value, ("none",))
            if rule_part[0] == "published" and r_status != "published":
                rule_part = ("small", None)
            cells[(court, category, EITHER)] = _cell(either, strict_part, rule_part)

    courts = []
    for court in COURTS:
        if main[main["court"] == court].empty:
            raise SimilarError(f"no eligible orders for {court}")
        share = labelled.get(court)
        if share is not None and not 0 <= share <= 1:
            raise SimilarError(f"{court}: labelled share {share!r} is not between 0 and 1")
        courts.append({"name": court, "labelled_share": share})
    categories = sorted(set(main["crime_type"]))
    if any(SEPARATOR in c or c == EITHER for c in categories):
        raise SimilarError("a category name contains the key separator")

    gap = None
    if gap_variants:
        rates = [v["gap_points"] for v in gap_variants["variants"]]
        gap = {"low": round(min(rates), 1), "high": round(max(rates), 1),
               "main": round(next(v["gap_points"] for v in gap_variants["variants"] if v["id"] == "1"), 1)}
    years = main["decision_year"].dropna()
    rule = C.JHARKHAND_RULE
    return {"min_cell": min_cell, "either": EITHER, "separator": SEPARATOR, "label": LABEL, "status": STATUS, "scope": MIN_CELL_SCOPE,
            "years": [int(years.min()), int(years.max())], "rule_sample": {"n": rule["sample_n"], "granted": rule["granted"]},
            "courts": courts, "categories": categories, "bail_types": list(BAIL_TYPES),
            "cells": {cell_key(*k): v for k, v in sorted(cells.items())}, "gap": gap,
            "caveats": list(standardized.get("caveats", []))}


def check_similar(doc: dict) -> list[str]:
    """Problems that must stop the build."""
    problems = []
    if doc.get("scope") != MIN_CELL_SCOPE:
        problems.append("similar: the statement of what the minimum is (a display rule, not a confidentiality guarantee) is missing or changed")
    cells, sep = doc["cells"], doc["separator"]
    for key, cell in cells.items():
        parts = key.split(sep)
        if len(parts) != 3 or parts[0] not in COURTS:
            problems.append(f"similar/{key}: bad key")
            continue
        if cell["n"] < doc["min_cell"]:
            problems.append(f"similar/{key}: below the minimum cell size but present")
        if not 0 <= cell["grants"] <= cell["n"]:
            problems.append(f"similar/{key}: grants outside 0..n")
        if not 0 <= cell["low"] <= cell["high"] <= 1:
            problems.append(f"similar/{key}: interval outside 0..1")
        for extra in ("strict", "recorded_only"):
            if extra in cell and (cell[extra]["n"] < doc["min_cell"] or not 0 <= cell[extra]["grants"] <= cell[extra]["n"]):
                problems.append(f"similar/{key}/{extra}: bad count")
        if "rule_n" in cell and cell["rule_n"] < doc["min_cell"]:
            problems.append(f"similar/{key}: rule count below the minimum")
        problems += [f"similar/{key}: unexpected field {f!r}" for f in cell if f not in CELL_FIELDS]
        if parts[2] == doc["either"]:
            kids = [cells.get(sep.join((parts[0], parts[1], b))) for b in BAIL_TYPES]
            if not all(kids):
                problems.append(f"similar/{key}: Either cell present without both of its parts")
            else:
                if cell["n"] != sum(k["n"] for k in kids) or cell["grants"] != sum(k["grants"] for k in kids):
                    problems.append(f"similar/{key}: Either cell is not the sum of its parts")
                # A sub-figure on the Either cell must not let a reader subtract a part that carries only a flag.
                if "strict" in cell and any("strict_small" in k for k in kids):
                    problems.append(f"similar/{key}: strict figure recoverable for a small part")
                if "recorded_only" in cell and any("recorded_small" in k for k in kids):
                    problems.append(f"similar/{key}: recorded-only figure recoverable for a small part")
    for court in doc["courts"]:
        if set(court) != {"name", "labelled_share"}:
            problems.append(f"similar/courts/{court.get('name')}: fields {sorted(court)} are not exactly name and labelled_share")
    return problems
