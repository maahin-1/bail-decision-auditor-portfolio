import logging

import pandas as pd

from .bail_filter import extract_sections, is_bail_relevant
from .custody import extract_custody_days
from .schema import UnifiedCase

REQUIRED_COLUMNS = ["text", "label", "name"]

logger = logging.getLogger(__name__)

PROGRESS_INTERVAL = 1000


def load_ildc_raw(csv_path: str) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"ILDC CSV missing required columns: {missing}")
    return df


def ildc_to_unified(df: pd.DataFrame) -> tuple[list[UnifiedCase], int]:
    """Filters ILDC (a general SC corpus) down to bail-relevant rows.

    Returns (unified bail-relevant cases, count of excluded non-bail rows).
    Exclusions are counted, never silently dropped, per FR-1's no-silent-loss
    requirement — callers are expected to log the excluded count.
    """
    cases: list[UnifiedCase] = []
    excluded = 0
    total = len(df)
    # itertuples avoids iterrows' per-row Series construction, which is
    # materially slower on frames with long text columns at ILDC's scale
    # (~9k rows of full judgment text).
    for i, row in enumerate(df.itertuples(index=False), start=1):
        text = str(row.text)
        if not is_bail_relevant(text):
            excluded += 1
        else:
            outcome = "bail_granted" if int(row.label) == 1 else "bail_denied"
            # Extracted from the full judgment text, not the 2000-char fact_summary.
            custody_days = extract_custody_days(text)
            cases.append(
                UnifiedCase(
                    case_id=f"ildc_{row.name}",
                    source_dataset="ildc",
                    offense_sections=extract_sections(text),
                    fact_summary=text[:2000],
                    court="Supreme Court of India",
                    outcome=outcome,
                    custody_duration_available=custody_days is not None,
                    custody_duration_days=custody_days,
                )
            )
        if i % PROGRESS_INTERVAL == 0 or i == total:
            logger.info("ILDC filtering: %d/%d rows processed", i, total)
    return cases, excluded
