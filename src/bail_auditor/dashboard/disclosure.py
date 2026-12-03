"""What the published dashboard files disclose, inspected together (spec 2026-11-11, step 5).

The 30-order minimum on "Cases like this" is a DISPLAY RULE: it stops a rate from resting on a handful of orders and it
stops the page itself from showing a withheld group by subtraction. It is not a confidentiality guarantee for the release.
The orders behind every group are public court records, and the precedent-orders file lists them one row each, so a count
for a group the Similar page withholds can be worked out from that file. This module measures that, from the finished
bundle and orders file, so the statement of scope can be checked against what is actually released. Aggregate counts only.
"""
from collections import Counter

MIN_CELL_SCOPE = (
    "The 30-order minimum is a display rule for the figures on this page. It keeps a rate from resting on a handful of "
    "orders and keeps this page from showing a withheld group by subtraction. It is not a confidentiality guarantee: the "
    "orders behind these groups are public court records, and the Precedent orders page lists them with its own, smaller "
    "minimum, so a count for a group this page withholds can still be worked out from that page."
)

OUTPUTS = (
    ("bundle.json", "Aggregate tables and charts; Cases like this cells (court, offence group, bail type) with at least 30 orders; "
                    "the original-audit lookup cells and, for them, one row per case (internal id, court, year, outcome)."),
    ("orders.json", "One row per eligible order: court, offence group, bail type, outcome, year, month, IPC section numbers and "
                    "the open-bucket path of the public order (its file name holds the case number). Sexual-offence rows carry no path. "
                    "The orders page lists a group only from 5 orders; the file itself holds every row."),
    ("manifest.json", "Build and release identity and the hash of each input; no case data."),
)


def disclosure_report(bundle: dict, orders: dict | None) -> dict:
    """Aggregate facts about what the two data files together let a reader count. No case identifiers."""
    similar = bundle.get("similar")
    report = {"scope": MIN_CELL_SCOPE, "outputs": [{"file": n, "carries": c} for n, c in OUTPUTS]}
    if similar:
        report["similar"] = {
            "min_cell": similar["min_cell"],
            "cells": len(similar["cells"]),
            "smallest_published": min(c["n"] for c in similar["cells"].values()),
            "scope_stated": similar.get("scope") == MIN_CELL_SCOPE,
        }
    if orders:
        d = orders["dicts"]
        groups = Counter((r[0], r[1], r[2]) for r in orders["rows"])
        report["orders"] = {
            "rows": len(orders["rows"]), "groups": len(groups), "page_min_cell": orders["min_cell"],
            "groups_under_30": sum(v < 30 for v in groups.values()), "groups_under_page_min": sum(v < orders["min_cell"] for v in groups.values()),
        }
        if similar:
            separator = similar["separator"]
            covered = {c["name"] for c in similar["courts"]}      # the page covers four courts; the orders file covers more
            withheld = []
            for (court, category, bail), n in groups.items():
                if d["courts"][court] not in covered:
                    continue
                key = separator.join((d["courts"][court], d["categories"][category], d["bail_types"][bail]))
                if key not in similar["cells"]:
                    withheld.append(n)
            report["countable_from_orders"] = {
                "courts_covered_by_similar": len(covered),
                "groups_in_those_courts_that_similar_does_not_publish": len(withheld),
                "of_which_under_30_orders": sum(1 for n in withheld if n < 30),
                "smallest_such_group": min(withheld) if withheld else None,
            }
    return report


def check_disclosure(report: dict) -> list:
    """Problems that would make the stated scope untrue (empty list = the statement matches what is released)."""
    problems = []
    similar = report.get("similar")
    if similar:
        if similar["smallest_published"] < similar["min_cell"]:
            problems.append("a Cases like this cell is published under the minimum")
        if not similar["scope_stated"]:
            problems.append("Cases like this does not carry the statement of what the 30-order minimum is (a display rule)")
    return problems
