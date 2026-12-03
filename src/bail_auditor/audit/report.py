import json
import math
import os
from pathlib import Path

import numpy as np

FORBIDDEN_KEYS = ("accused_name", "judge", "case_title", "accused_gender")
FORBIDDEN_PHRASES = ("likely to", "will be granted", "will be denied", "your case", "your client", "this case")


def finite_or_none(value):
    """Recursively replace non-finite floats with None and numpy scalars with Python ones (strict JSON)."""
    if isinstance(value, dict):
        return {str(k): finite_or_none(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [finite_or_none(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def write_report_atomically(path: Path, report: dict) -> None:
    """Temp file in the same directory, then os.replace: a crash never leaves a truncated report."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(finite_or_none(report), indent=2, allow_nan=False), encoding="utf-8")
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _walk_keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from _walk_keys(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _walk_keys(v)


def check_guardrails(report: dict) -> None:
    """FR-6: no identifying keys and no predictive wording anywhere in the report."""
    bad_keys = sorted({k for k in _walk_keys(report) for f in FORBIDDEN_KEYS if f in k.lower()})
    if bad_keys:
        raise ValueError(f"report contains forbidden keys: {bad_keys}")
    text = json.dumps(finite_or_none(report), allow_nan=False).lower()
    bad = [p for p in FORBIDDEN_PHRASES if p in text]
    if bad:
        raise ValueError(f"report contains forbidden phrasing: {bad}")


def build_caveats(power: dict) -> list:
    drops = power.get("drops", {})
    if drops:
        parts = "; ".join(
            f"{float(k) * 100:.0f}-point drop in one region: flagged by the main analysis in "
            f"{v['main_power'] * 100:.0f}% of simulated trials, a headline (robust) finding in "
            f"{v['robust_power'] * 100:.0f}%"
            for k, v in drops.items()
        )
        limit = (
            "Detection limit (synthetic outcomes on the real data structure; figures average over regions and "
            f"power varies strongly with a region's sample size, see power.drops.*.per_region): {parts}. Effects "
            "smaller than these cannot be reliably detected with this data; absence of a flag is not evidence of "
            "consistency."
        )
    else:
        limit = ("Detection limit: no region had enough cases for a power simulation; absence of a flag is not "
                 "evidence of consistency.")
    return [
        limit,
        "Associations in this dataset only. Bail1200 is a curated sample of 1,200 judgments, not a random sample of "
        "Indian bail decisions, and unmeasured legal factors differ by region. A flag is a signal to examine the "
        "judgments of that region, not evidence of bias.",
        "Status: robust = flagged by the main analysis and confirmed, in the same direction, by both the "
        "punishment-tier and the criminal-history analyses; sensitive = at least one of those analyses tested the "
        "region and did not confirm it (or the peeling did not converge); untestable = a sensitivity analysis had "
        "too few cases left to test the region. Only robust is a headline finding.",
        "Regions flagged in a pass are removed from the other regions' reference until the flagged set is stable "
        "(peeling), so that one extreme region does not make the rest look deviant. p-values after the first pass "
        "are conditional on that data-chosen exclusion and the permutation still shuffles the excluded regions' "
        "cases, so they are slightly optimistic.",
        "Eligibility and groups rest on Bail1200's own annotations (bail_cancellation_case, bail_type, crime_type), "
        "checked only by the annotation cross-check. If annotators saw the outcome, these choices are not purely "
        "outcome-independent.",
        "Narcotics cases are not adjusted for the NDPS quantity class (small, intermediate or commercial; the "
        "twin conditions of Section 37 apply to commercial quantity), which is a major driver of NDPS bail "
        "outcomes. Regional differences in that mix can look like inconsistency. Most Narcotics cases carry no "
        "IPC section and so drop out of the punishment-tier analysis (see tier_unknown_by_crime_type), which "
        "means a flag driven by them cannot become a headline (robust) finding.",
        "All statements describe already-decided cases in aggregate: of N comparable cases in a region, M were "
        "granted versus E expected from the other regions' rates for the same offense type and bail type.",
    ]
