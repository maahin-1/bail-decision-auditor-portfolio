"""Stable private identity for an order (spec 2026-11-12; handoff P0-1 item 2).

The audit frame's `case_id` (awshc_000123) is a row position in a sorted table: it changes when orders are added, so a review
sheet keyed on it silently points at a different order after a rebuild. `order_uid` is derived from the source record key
(case number, decision date, bench) and so does not move. It is PRIVATE: it is a hash, but a hash of a case number can be
recomputed by anyone who has the case numbers, so it belongs only in local review files and tables, never in a published
bundle. Public identifiers stay opaque and separate. An ambiguous join (two rows with one uid) is refused, not resolved.
"""
import hashlib

import pandas as pd

KEYS = ["cnr", "decided", "bench"]


class IdentityError(Exception):
    """Two orders share a key, or a key part is missing."""


def order_uid(cnr: str, decided, bench: str) -> str:
    if cnr is None or pd.isna(cnr) or decided is None or pd.isna(decided) or bench is None or pd.isna(bench):
        raise IdentityError("an order key needs a case number, a decision date and a bench")
    day = pd.Timestamp(decided).strftime("%Y-%m-%d")
    return "o_" + hashlib.sha256(f"{cnr}|{day}|{bench}".encode("utf-8")).hexdigest()[:16]


def add_order_uid(table: pd.DataFrame) -> pd.DataFrame:
    """The table with an `order_uid` column. Refuses missing key parts and duplicate keys."""
    missing = [c for c in KEYS if c not in table.columns]
    if missing:
        raise IdentityError(f"the table lacks key columns {missing}")
    uids = [order_uid(c, d, b) for c, d, b in zip(table["cnr"], table["decided"], table["bench"])]
    out = table.assign(order_uid=uids)
    repeated = out["order_uid"].duplicated(keep=False)
    if repeated.any():
        raise IdentityError(f"{int(repeated.sum())} rows share an order key; the join would be ambiguous")
    return out


def legacy_case_id_map(features: pd.DataFrame) -> pd.DataFrame:
    """order_uid -> the sequential audit-frame case_id this table produces, so an older review keyed on case_id can be migrated.

    The audit frame numbers orders after sorting by court, decision date and case number; this repeats that sort. The map is only
    valid for the table it was built from, because the numbers shift whenever the table changes.
    """
    ordered = add_order_uid(features).sort_values(["court", "decided", "cnr"], kind="stable").reset_index(drop=True)
    return pd.DataFrame({"order_uid": ordered["order_uid"], "legacy_case_id": [f"awshc_{i:06d}" for i in range(len(ordered))]})


def table_fingerprint(features: pd.DataFrame) -> str:
    """Hash of the set of order identities in a table. Record it beside any review keyed by a sequential case_id: the ids are only
    meaningful for the exact table they were numbered from, and this says which table that was."""
    uids = sorted(add_order_uid(features)["order_uid"])
    return hashlib.sha256("\n".join(uids).encode("utf-8")).hexdigest()


def migrate_legacy_ids(rows: pd.DataFrame, id_column: str, features: pd.DataFrame, recorded_fingerprint: str | None) -> pd.DataFrame:
    """Re-key annotation rows from sequential case_ids (awshc_000123) to order_uid. Refuses unless the caller can show that the ids were
    numbered from THIS table: a review made against an older table would otherwise join, silently, to different orders.

    `recorded_fingerprint` is table_fingerprint of the table the ids came from, noted when the review was made. Reviews made before
    this existed carry none, and cannot be migrated: re-draw them with the review tooling, which keys on order_uid.
    """
    if not recorded_fingerprint:
        raise IdentityError("no table fingerprint was recorded with this review, so its sequential case_ids cannot be tied to orders; "
                            "re-draw the sample with scripts/review_tool.py (it keys on order_uid)")
    if recorded_fingerprint != table_fingerprint(features):
        raise IdentityError("the table has changed since this review was keyed (fingerprint differs); the sequential case_ids now name other orders")
    mapping = legacy_case_id_map(features)
    unknown = sorted(set(rows[id_column]) - set(mapping["legacy_case_id"]))
    if unknown:
        raise IdentityError(f"{len(unknown)} review ids are not in the table (for example {unknown[0]})")
    return rows.merge(mapping, left_on=id_column, right_on="legacy_case_id", how="left", validate="many_to_one")
