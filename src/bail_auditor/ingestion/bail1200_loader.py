import ast
import re

import pandas as pd

from .custody import extract_custody_days
from .schema import UnifiedCase

REQUIRED_COLUMNS = ["case_id", "court", "ipc_sections", "bail_outcome", "facts"]


def load_bail1200_raw(csv_path: str) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"IndianBailJudgments-1200 CSV missing required columns: {missing}")
    return df


def _normalize_outcome(raw_outcome: str) -> str:
    value = str(raw_outcome).strip().lower()
    if "grant" in value:
        return "bail_granted"
    if "den" in value or "reject" in value or "dismiss" in value:
        return "bail_denied"
    raise ValueError(f"Unrecognized bail_outcome value: {raw_outcome!r}")


def _split_sections(raw_sections) -> list[str]:
    if pd.isna(raw_sections) or not str(raw_sections).strip():
        return []
    raw = str(raw_sections).strip()
    if raw.startswith("[") and raw.endswith("]"):
        try:
            parsed = ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            parsed = None
        if isinstance(parsed, (list, tuple)):
            return [str(s).strip() for s in parsed if str(s).strip()]
    parts = re.split(r"[,/;]|\band\b", raw)
    return [p.strip() for p in parts if p.strip()]


def _opt_text(row, col):
    if col not in row.index or pd.isna(row[col]):
        return None
    text = str(row[col]).strip()
    return text or None


def _opt_bool(row, col):
    if col not in row.index or pd.isna(row[col]):
        return None
    value = row[col]
    if isinstance(value, str):
        lowered = value.strip().lower()
        return True if lowered == "true" else False if lowered == "false" else None
    return bool(value)


def _opt_year(row, col="date"):
    if col not in row.index:
        return None
    parsed = pd.to_datetime(row[col], errors="coerce")
    return None if pd.isna(parsed) else int(parsed.year)


def bail1200_to_unified(df: pd.DataFrame) -> list[UnifiedCase]:
    cases: list[UnifiedCase] = []
    for _, row in df.iterrows():
        # Custody is read from every narrative field (and the judgment date for
        # "in custody since <date>"), but only `facts` becomes model input.
        narrative = " ".join(
            str(row[c]) for c in ("facts", "judgment_reason", "summary")
            if c in row.index and pd.notna(row[c])
        )
        custody_days = extract_custody_days(
            narrative, row["date"] if "date" in row.index else None
        )
        cases.append(
            UnifiedCase(
                case_id=f"bail1200_{row['case_id']}",
                source_dataset="bail1200",
                offense_sections=_split_sections(row["ipc_sections"]),
                fact_summary=str(row["facts"]),
                court=str(row["court"]),
                outcome=_normalize_outcome(row["bail_outcome"]),
                custody_duration_available=custody_days is not None,
                custody_duration_days=custody_days,
                bail_type=_opt_text(row, "bail_type"),
                bail_cancellation_case=_opt_bool(row, "bail_cancellation_case"),
                crime_type=_opt_text(row, "crime_type"),
                prior_cases=_opt_text(row, "prior_cases"),
                region=_opt_text(row, "region"),
                special_laws=_opt_text(row, "special_laws"),
                decision_year=_opt_year(row),
            )
        )
    return cases
