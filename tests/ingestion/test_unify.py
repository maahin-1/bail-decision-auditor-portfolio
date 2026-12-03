import logging
import os

import pandas as pd
import pytest

from bail_auditor.ingestion.unify import build_unified_dataset, deduplicate_cases

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
ILDC_FIXTURE = os.path.join(FIXTURES, "ildc_sample.csv")
BAIL1200_FIXTURE = os.path.join(FIXTURES, "bail1200_sample.csv")


def test_build_unified_dataset_combines_both_sources_with_no_silent_loss():
    df = build_unified_dataset(
        ildc_csv_path=ILDC_FIXTURE,
        bail1200_csv_path=BAIL1200_FIXTURE,
    )
    # 2 bail-relevant ILDC rows (3 of 5 excluded as non-bail) + 5 bail1200 rows
    assert len(df) == 7
    assert set(df["source_dataset"]) == {"ildc", "bail1200"}
    assert df["custody_duration_available"].sum() == 0


def test_build_unified_dataset_logs_exclusion_and_coverage_counts(caplog):
    with caplog.at_level(logging.INFO):
        build_unified_dataset(
            ildc_csv_path=ILDC_FIXTURE,
            bail1200_csv_path=BAIL1200_FIXTURE,
        )
    messages = " ".join(caplog.messages)
    assert "excluded" in messages.lower()
    assert "custody" in messages.lower()


def _row(case_id, outcome="bail_granted", text="facts"):
    return {
        "case_id": case_id,
        "source_dataset": "ildc",
        "offense_sections": "",
        "fact_summary": text,
        "court": "Supreme Court of India",
        "outcome": outcome,
        "custody_duration_available": False,
        "custody_duration_days": None,
    }


def test_deduplicate_cases_drops_identical_repeats_and_counts_them():
    df = pd.DataFrame([_row("ildc_1"), _row("ildc_1"), _row("ildc_2")])
    deduped, dropped = deduplicate_cases(df)
    assert dropped == 1
    assert deduped["case_id"].tolist() == ["ildc_1", "ildc_2"]


def test_deduplicate_cases_leaves_a_unique_frame_unchanged():
    df = pd.DataFrame([_row("ildc_1"), _row("ildc_2")])
    deduped, dropped = deduplicate_cases(df)
    assert dropped == 0
    assert len(deduped) == 2


def test_deduplicate_cases_raises_when_same_id_has_conflicting_outcomes():
    df = pd.DataFrame([_row("ildc_1", "bail_granted"), _row("ildc_1", "bail_denied")])
    with pytest.raises(ValueError, match="conflicting"):
        deduplicate_cases(df)


def test_deduplicate_cases_raises_when_same_id_has_conflicting_text():
    df = pd.DataFrame([_row("ildc_1", text="one"), _row("ildc_1", text="two")])
    with pytest.raises(ValueError, match="conflicting"):
        deduplicate_cases(df)


def test_deduplicate_cases_treats_missing_text_as_conflict():
    df = pd.DataFrame([_row("ildc_1", text="one"), _row("ildc_1", text=float("nan"))])
    with pytest.raises(ValueError, match="conflicting"):
        deduplicate_cases(df)


def test_deduplicate_cases_treats_missing_outcome_as_conflict():
    df = pd.DataFrame([_row("ildc_1", "bail_granted"), _row("ildc_1", None)])
    with pytest.raises(ValueError, match="conflicting"):
        deduplicate_cases(df)


def test_build_unified_dataset_has_new_columns_with_nullable_dtypes():
    from bail_auditor.ingestion.schema import UNIFIED_COLUMNS

    df = build_unified_dataset(ildc_csv_path=ILDC_FIXTURE, bail1200_csv_path=BAIL1200_FIXTURE)
    assert list(df.columns) == UNIFIED_COLUMNS
    assert str(df["decision_year"].dtype) == "Int64"
    assert str(df["bail_cancellation_case"].dtype) == "boolean"
    assert df.loc[df["source_dataset"] == "ildc", "region"].isna().all()
