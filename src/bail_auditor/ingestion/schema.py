from dataclasses import dataclass
from typing import Optional

UNIFIED_COLUMNS = [
    "case_id",
    "source_dataset",
    "offense_sections",
    "fact_summary",
    "court",
    "outcome",
    "custody_duration_available",
    "custody_duration_days",
    "bail_type",
    "bail_cancellation_case",
    "crime_type",
    "prior_cases",
    "region",
    "special_laws",
    "decision_year",
]

VALID_OUTCOMES = {"bail_granted", "bail_denied"}


@dataclass
class UnifiedCase:
    case_id: str
    source_dataset: str
    offense_sections: list[str]
    fact_summary: str
    court: str
    outcome: str
    custody_duration_available: bool
    custody_duration_days: Optional[float] = None
    bail_type: Optional[str] = None
    bail_cancellation_case: Optional[bool] = None
    crime_type: Optional[str] = None
    prior_cases: Optional[str] = None
    region: Optional[str] = None
    special_laws: Optional[str] = None
    decision_year: Optional[int] = None

    def __post_init__(self) -> None:
        if self.outcome not in VALID_OUTCOMES:
            raise ValueError(f"outcome must be one of {VALID_OUTCOMES}, got {self.outcome!r}")

    def to_row(self) -> dict:
        return {
            "case_id": self.case_id,
            "source_dataset": self.source_dataset,
            "offense_sections": ";".join(self.offense_sections),
            "fact_summary": self.fact_summary,
            "court": self.court,
            "outcome": self.outcome,
            "custody_duration_available": self.custody_duration_available,
            "custody_duration_days": self.custody_duration_days,
            "bail_type": self.bail_type,
            "bail_cancellation_case": self.bail_cancellation_case,
            "crime_type": self.crime_type,
            "prior_cases": self.prior_cases,
            "region": self.region,
            "special_laws": self.special_laws,
            "decision_year": self.decision_year,
        }
