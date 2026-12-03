"""Load the third-party IBPS copy and derive the audit frame (design spec sections 2 and 3).

Only structured fields are read. Free text (case details, reasoning, statute details, health, prior-record
charges) is dropped at load and nothing derived from it is used. Case numbers are read once for the court
and filing year and never stored.
"""
import json
import re
from pathlib import Path

import pandas as pd

from ..audit.annotation import CROSSWALK, section_matches
from ..audit.ipc import AUXILIARY, IPC_MAX
from ..audit.tiers import SECTION_TIER, TIER_ORDER

KEEP = ("CNR", "bail_type", "outcome", "statutes", "past_criminal_record_exists")
COURTS = {"KLHC": "Kerala", "JHHC": "Jharkhand", "HCBM": "Bombay", "UPHC": "Allahabad", "CGHC": "Chhattisgarh"}
BAIL_TYPES = {"regular-bail": "Regular", "anticipatory-bail": "Anticipatory"}
OUTCOMES = {"bail granted": 1, "bail not granted": 0}
EXCLUSION_REASONS = ("unparseable_case_number", "bail_type_not_regular_or_anticipatory", "invalid_outcome",
                     "no_offense_information")
CNR = re.compile(r"^([A-Z]{4})(\d{2})(\d{6})(\d{4})$")
_IPC = re.compile(r"^\s*(\d+)([A-Za-z]{0,4})\s+IPC\s*$", re.I)
# Fixed order of the IPC-section mapping; every entry reuses the Phase 3 crosswalk rule for that type.
SECTION_ORDER = ("Murder", "Attempt to Murder", "Sexual Offense", "Kidnapping", "Dowry Harassment",
                 "Fraud or Cheating", "Theft or Robbery", "Extortion")
_IT_ACT = re.compile(r"(?<![a-z])it act|information technology")
_DOWRY = re.compile(r"dowry|(?<![a-z])dp act")


def load_ibps(path) -> pd.DataFrame:
    """Structured fields only; everything else in the file is discarded immediately."""
    records = json.loads(Path(path).read_text(encoding="utf-8"))
    return pd.DataFrame([{k: r.get(k) for k in KEEP} for r in records])


def ipc_section(statute):
    """Section id of a `<number><suffix> IPC` statute, repairing scraper artefacts (506II -> 506)."""
    m = _IPC.match(str(statute))
    if not m:
        return None
    number = int(m.group(1))
    if not 1 <= number <= IPC_MAX:
        return None
    suffix = m.group(2).upper()
    for keep in range(len(suffix), 0, -1):
        candidate = f"{number}{suffix[:keep]}"
        if candidate in SECTION_TIER or candidate in AUXILIARY:
            return candidate
    return str(number)


def _number(section) -> int:
    return int(re.match(r"\d+", section).group())


def primary_section(sections):
    """Highest punishment tier, ties to the lowest section number; sections absent from the tier table rank last."""
    def key(section):
        tier = SECTION_TIER.get(section)
        return (-(TIER_ORDER.index(tier) if tier else -1), _number(section), section)

    return min(sections, key=key) if sections else None


def crime_type(statutes, sections) -> str:
    text = " | ".join(str(s).lower() for s in statutes)
    if "ndps" in text or "narcotic" in text:
        return "Narcotics"
    if "pocso" in text or "protection of children" in text:
        return "Sexual Offense"
    if _DOWRY.search(text):
        return "Dowry Harassment"
    if _IT_ACT.search(text):
        return "Cyber Crime"
    primary = primary_section(sections)
    if primary is not None:
        for name in SECTION_ORDER:
            if section_matches(primary, CROSSWALK[name]):
                return name
    return "Others"


def year_band(year, start=2010, width=3) -> str:
    if year < start:
        return f"<{start}"
    top = start + width * ((2021 - start) // width + 1)
    if year >= top:
        return f"{top}+"
    low = start + width * ((year - start) // width)
    return f"{low}-{str(low + width - 1)[-2:]}"


def _prior(value) -> str:
    return "Yes" if value is True else "No" if value is False else "Unknown"


def prepare(raw: pd.DataFrame, band_start=2010, band_width=3):
    """Return (eligible frame, exclusion counts). Each case gets exactly one reason or none."""
    rows, excluded = [], {reason: 0 for reason in EXCLUSION_REASONS}
    for position, r in enumerate(raw.itertuples(index=False)):
        m = CNR.match(str(r.CNR))
        if not m:
            excluded["unparseable_case_number"] += 1
            continue
        if r.bail_type not in BAIL_TYPES:
            excluded["bail_type_not_regular_or_anticipatory"] += 1
            continue
        if r.outcome not in OUTCOMES:
            excluded["invalid_outcome"] += 1
            continue
        statutes = [str(s) for s in (r.statutes if isinstance(r.statutes, list) else [])]
        sections = sorted({s for s in map(ipc_section, statutes) if s})
        substantive = [s for s in sections if s not in AUXILIARY]
        others = [s for s in statutes if ipc_section(s) is None and not str(s).lower().endswith("crpc")]
        if not substantive and not others:
            excluded["no_offense_information"] += 1
            continue
        year = int(m.group(4))
        rows.append({
            "case_id": f"ibps_{position:06d}", "region": COURTS.get(m.group(1), m.group(1)),
            "filing_year": year, "year_band": year_band(year, band_start, band_width),
            "bail_type": BAIL_TYPES[r.bail_type], "outcome_bin": OUTCOMES[r.outcome],
            "prior_cases": _prior(r.past_criminal_record_exists),
            "crime_type": crime_type(statutes, substantive), "offense_sections": ";".join(substantive),
        })
    frame = pd.DataFrame(rows)
    counts = {"total": int(len(raw)), "eligible": int(len(frame)), "excluded": excluded}
    if counts["eligible"] + sum(excluded.values()) != counts["total"]:
        raise ValueError("eligible plus excluded cases do not add up to the total")
    return frame, counts


def year_groups(df) -> pd.Series:
    return (df["crime_type"].astype(str) + " | " + df["bail_type"].astype(str) + " | year:"
            + df["year_band"].astype(str)).astype(object)


def has_free_text(frame: pd.DataFrame) -> bool:
    """True if the frame carries any column the loader should have dropped (used by tests)."""
    return bool({"case_details", "reasoning", "statute_details", "health_condition", "CNR"} & set(frame.columns))


__all__ = ["load_ibps", "prepare", "ipc_section", "primary_section", "crime_type", "year_band", "year_groups",
           "COURTS", "EXCLUSION_REASONS", "has_free_text"]
