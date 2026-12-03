"""Sensitivity of the court gap to the choice of adjustment (spec amendment 2026-11-06, step B).

Variants are fixed in the amendment and listed in VARIANTS; none is chosen as the headline. Descriptive only. Each row
holds the adjusted (or crude) rate per court, the gap in points, the highest and lowest court, whether the order of the
courts is the one of the published method, and the strata used. No case-level data leaves this module.
"""
import pandas as pd

from .standardize import standardized_rates

MAIN_STRATA = ["crime_type", "bail_type"]
LATE_YEAR = 2023            # variant 4 keeps decisions up to and including this year
RULE_DISCOUNT = 0.9         # variant 8: probability that a rule-recovered order was granted
VARIANTS = ("1", "2", "3", "4", "5:<each court>", "6", "7", "8")


def _row(vid, label, rates: dict, n: int, used, total) -> dict:
    ordered = sorted(rates, key=rates.get, reverse=True)
    return {"id": vid, "label": label, "rates": {c: float(r) for c, r in rates.items()}, "n": int(n),
            "gap_points": float((max(rates.values()) - min(rates.values())) * 100),
            "highest": ordered[0], "lowest": ordered[-1], "order": ordered,
            "strata_used": used, "strata_total": total}


def _standardized(vid, label, frame, *, n_boot, seed, strata=None, reference=None) -> dict:
    out = standardized_rates(frame, min_cell=5, n_boot=n_boot, seed=seed, strata=strata, reference=reference)
    rates = dict(zip(out["table"]["court"], out["table"]["adjusted_rate"]))
    return _row(vid, label, rates, len(frame), out["support"]["strata_used"], out["support"]["strata_total"])


def gap_variants(eligible: pd.DataFrame, *, n_boot: int = 2000, seed: int = 7, rule_court: str) -> list[dict]:
    """eligible: `region`, `crime_type`, `bail_type`, `decision_year`, `outcome_bin`, `rule_recovered` (bool).

    `rule_court` is the region whose rule-recovered orders variants 7 and 8 change (Jharkhand).
    """
    kw = dict(n_boot=n_boot, seed=seed)
    rows = [_standardized("1", "crime category by bail type (published method)", eligible, **kw)]
    rows.append(_standardized("2", "crime category only", eligible, strata=["crime_type"], **kw))
    rows.append(_standardized("3", "crime category by bail type by decision year", eligible,
                              strata=MAIN_STRATA + ["decision_year"], **kw))
    rows.append(_standardized("4", f"published method, decisions up to {LATE_YEAR}",
                              eligible[eligible["decision_year"] <= LATE_YEAR], **kw))
    for court in sorted(eligible["region"].unique()):
        rows.append(_standardized(f"5:{court}", f"published method, reference mix of {court}", eligible, reference=court, **kw))
    crude = eligible.groupby("region")["outcome_bin"].mean().to_dict()
    rows.append(_row("6", "crude, unadjusted", crude, len(eligible), None, None))
    recorded = eligible[~((eligible["region"] == rule_court) & eligible["rule_recovered"])]
    rows.append(_standardized("7", f"published method, {rule_court} on recorded outcomes only", recorded, **kw))
    discounted = eligible.assign(outcome_bin=eligible["outcome_bin"].where(
        ~((eligible["region"] == rule_court) & eligible["rule_recovered"]), RULE_DISCOUNT))
    rows.append(_standardized("8", f"published method, {rule_court} rule-recovered orders counted granted with probability {RULE_DISCOUNT}",
                              discounted, **kw))
    main_order = rows[0]["order"]
    for row in rows:
        row["same_order_as_main"] = row["order"] == main_order
    return rows
