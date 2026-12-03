import re

import pandas as pd

from .eligibility import classify_eligibility
from .groups import main_groups
from .label_review import AGENT_WRONG_LABELS, CLEAR_LABEL_ERRORS
from .report import check_guardrails, finite_or_none, write_report_atomically
from .sensitivity import run_region_audit

LABEL = ("POST HOC data-quality checks, added 2026-10-12 after the pre-registered Phase 3 result was known. "
         "They do not change any status in consistency_report.json.")
AGENT_LABEL = ("POST HOC sensitivity check, added 2026-11-04 after the pre-registered Phase 3 result was known: the "
               "audit rerun without the cases an owner-delegated agent review marked as wrong labels. No person has "
               "read these cases. It does not change any status in consistency_report.json.")
BNS_FROM_YEAR = 2024
# NDPS small / commercial quantity thresholds in grams: Notification S.O. 1055(E), 19 Oct 2001
# (entries verified 2026-10-12 against secondary sources quoting it: ganja 1 kg / 20 kg, charas 100 g / 1 kg,
# heroin 5 g / 250 g, opium 25 g / 2.5 kg, poppy straw 1 kg / 50 kg, cocaine 2 g / 100 g). "Brown sugar" and
# "smack" are treated as heroin. Small = LESS than the notified quantity (s.2(xxiiia)); commercial = GREATER
# than it (s.2(viia)); anything in between, including exactly a threshold, is intermediate.
NDPS_THRESHOLDS_G = {
    "ganja": (1000, 20000), "cannabis": (1000, 20000),
    "charas": (100, 1000), "hashish": (100, 1000),
    "heroin": (5, 250), "smack": (5, 250), "brown sugar": (5, 250),
    "opium": (25, 2500),
    "poppy straw": (1000, 50000), "poppy husk": (1000, 50000), "doda": (1000, 50000),
    "cocaine": (2, 100),
}
_WEIGHT = re.compile(r"(\d+(?:\.\d+)?)\s*(kilograms?|kgs?|grams?|gms?|g)\b", re.I)
_DRUG = re.compile("|".join(sorted(map(re.escape, NDPS_THRESHOLDS_G), key=len, reverse=True)), re.I)
_STATED = re.compile(r"\b(commercial|intermediate|small)\s+quantity", re.I)
_BAND_ORDER = ("small", "intermediate", "commercial")
NEAR = 80  # characters between a weight and a drug name


def _grams(value, unit):
    return float(value) * (1000.0 if unit.lower().startswith("k") else 1.0)


def narcotics_band(facts) -> str:
    """NDPS quantity band from the facts text: a stated band wins; otherwise the largest band
    implied by a weight within NEAR characters of a known drug name; else 'unspecified'."""
    if not isinstance(facts, str):
        return "unspecified"
    stated = [m.group(1).lower() for m in _STATED.finditer(facts)]
    if stated:
        return max(stated, key=_BAND_ORDER.index)
    bands = []
    drugs = [(m.start(), m.group(0).lower()) for m in _DRUG.finditer(facts)]
    for w in _WEIGHT.finditer(facts):
        near = [d for pos, d in drugs if abs(pos - w.start()) <= NEAR]
        if not near:
            continue
        small, commercial = NDPS_THRESHOLDS_G[near[0]]
        grams = _grams(w.group(1), w.group(2))
        bands.append("small" if grams < small else "commercial" if grams > commercial else "intermediate")
    return max(bands, key=_BAND_ORDER.index) if bands else "unspecified"


def narcotics_quantity_groups(df):
    band = df["fact_summary"].map(narcotics_band)
    base = main_groups(df)
    return pd.Series([f"{g} | qty:{b}" if c == "Narcotics" else g
                      for g, c, b in zip(base, df["crime_type"], band)], index=df.index, dtype=object)


def _eligible(unified, cfg):
    elig = classify_eligibility(unified, cfg)
    df = unified[elig["eligible"].to_numpy()].reset_index(drop=True).copy()
    df["outcome_bin"] = (df["outcome"] == "bail_granted").astype(int)
    return df


def _summary(result, extra):
    regions = result["regions"]
    return {
        **extra,
        "statuses": dict(zip(regions["region"], regions["status"])),
        "flagged_main": regions.loc[regions["flagged"], "region"].tolist(),
        "robust": regions.loc[regions["status"] == "robust", "region"].tolist(),
        "regions": regions.to_dict(orient="records"),
    }


def run_quality_checks(unified, cfg) -> dict:
    df = _eligible(unified, cfg)
    year = pd.to_numeric(df["decision_year"], errors="coerce")

    no_errors = df[~df["case_id"].isin(CLEAR_LABEL_ERRORS)].reset_index(drop=True)
    bns_safe = df.assign(offense_sections=df["offense_sections"].where(~(year >= BNS_FROM_YEAR), ""))
    bands = df.loc[df["crime_type"] == "Narcotics", "fact_summary"].map(narcotics_band).value_counts()

    report = {
        "label": LABEL,
        "label_errors_excluded": _summary(run_region_audit(no_errors, cfg),
                                          {"excluded": int(len(df) - len(no_errors))}),
        "bns_upper_bound": _summary(run_region_audit(bns_safe, cfg),
                                    {"sections_dropped_for_cases_decided_from": BNS_FROM_YEAR,
                                     "cases_affected": int((year >= BNS_FROM_YEAR).sum())}),
        "narcotics_quantity": _summary(run_region_audit(df, cfg, main_strata=narcotics_quantity_groups(df)),
                                       {"band_counts": {k: int(v) for k, v in bands.items()}}),
    }
    report = finite_or_none(report)
    check_guardrails(report)
    return report


def write_quality_outputs(report, out_dir) -> None:
    from pathlib import Path

    write_report_atomically(Path(out_dir) / "posthoc_quality.json", report)


def compare_runs(run, other) -> dict:
    """A run holds against another only if flagged regions, robust regions and every status are identical."""
    regions = sorted(set(run["statuses"]) | set(other["statuses"]))
    changed = [{"region": r, "from": other["statuses"].get(r), "to": run["statuses"].get(r)}
               for r in regions if run["statuses"].get(r) != other["statuses"].get(r)]
    same_sets = (set(run["flagged_main"]) == set(other["flagged_main"])
                 and set(run["robust"]) == set(other["robust"]))
    return {"holds": same_sets and not changed, "changed": changed}


def run_agent_label_check(unified, cfg, main, six_excluded) -> dict:
    """main and six_excluded: dicts with statuses, flagged_main and robust, from the runs already on file."""
    df = _eligible(unified, cfg)
    kept = df[~df["case_id"].isin(AGENT_WRONG_LABELS)].reset_index(drop=True)
    excluded = int(len(df) - len(kept))
    run = _summary(run_region_audit(kept, cfg), {})
    report = {
        "label": AGENT_LABEL,
        "listed": len(AGENT_WRONG_LABELS),
        "excluded": excluded,
        "listed_not_eligible": len(AGENT_WRONG_LABELS) - excluded,
        "run": run,
        "against_main": compare_runs(run, main),
        "against_six_excluded": compare_runs(run, six_excluded),
    }
    report = finite_or_none(report)
    check_guardrails(report)
    return report
