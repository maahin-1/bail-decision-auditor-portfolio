import logging

import pandas as pd

from .bail1200_loader import bail1200_to_unified, load_bail1200_raw
from .ildc_loader import ildc_to_unified, load_ildc_raw
from .schema import UNIFIED_COLUMNS

logger = logging.getLogger(__name__)


def deduplicate_cases(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """One row per case_id. IL-TUR's train/dev/test splits overlap, so the same
    case can arrive twice. Identical repeats are dropped (and counted); a repeat
    whose outcome or text differs is a data-integrity error, not something to
    resolve silently.
    """
    repeated = df[df["case_id"].duplicated(keep=False)]
    if not repeated.empty:
        differing = repeated.groupby("case_id")[["outcome", "fact_summary"]].nunique(dropna=False).gt(1)
        conflicting = differing.any(axis=1)
        if conflicting.any():
            ids = sorted(conflicting[conflicting].index)[:5]
            raise ValueError(f"case_ids repeated with conflicting outcome or text: {ids}")
    deduped = df.drop_duplicates(subset="case_id", keep="first").reset_index(drop=True)
    return deduped, len(df) - len(deduped)


def build_unified_dataset(ildc_csv_path: str, bail1200_csv_path: str) -> pd.DataFrame:
    ildc_raw = load_ildc_raw(ildc_csv_path)
    ildc_cases, ildc_excluded = ildc_to_unified(ildc_raw)
    logger.info(
        "ILDC: loaded %d raw rows, %d bail-relevant, %d excluded (non-bail)",
        len(ildc_raw),
        len(ildc_cases),
        ildc_excluded,
    )

    bail1200_raw = load_bail1200_raw(bail1200_csv_path)
    bail1200_cases = bail1200_to_unified(bail1200_raw)
    logger.info(
        "IndianBailJudgments-1200: loaded %d raw rows, %d unified",
        len(bail1200_raw),
        len(bail1200_cases),
    )

    all_cases = ildc_cases + bail1200_cases
    rows = [c.to_row() for c in all_cases]
    df = pd.DataFrame(rows, columns=UNIFIED_COLUMNS)

    df["decision_year"] = df["decision_year"].astype("Int64")
    df["bail_cancellation_case"] = df["bail_cancellation_case"].astype("boolean")

    df, duplicates = deduplicate_cases(df)
    logger.info(
        "Dropped %d repeated cases (repeated case_id)", duplicates
    )

    no_custody = int((~df["custody_duration_available"]).sum())
    total = len(df)
    pct = (100 * no_custody / total) if total else 0.0
    logger.info(
        "Custody duration unavailable for %d/%d cases (%.1f%%)", no_custody, total, pct
    )

    return df
