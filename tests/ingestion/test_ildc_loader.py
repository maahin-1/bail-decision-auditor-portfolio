import os

from bail_auditor.ingestion.ildc_loader import load_ildc_raw, ildc_to_unified

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "ildc_sample.csv")


def test_load_ildc_raw_loads_every_row():
    df = load_ildc_raw(FIXTURE)
    assert len(df) == 5


def test_ildc_to_unified_filters_non_bail_and_maps_outcome():
    df = load_ildc_raw(FIXTURE)
    cases, excluded = ildc_to_unified(df)
    assert excluded == 3
    assert len(cases) == 2
    outcomes = {c.case_id: c.outcome for c in cases}
    assert outcomes["ildc_case_bail_granted"] == "bail_granted"
    assert outcomes["ildc_case_bail_denied"] == "bail_denied"


def test_ildc_to_unified_extracts_sections_and_sets_no_custody_data():
    df = load_ildc_raw(FIXTURE)
    cases, _ = ildc_to_unified(df)
    granted = next(c for c in cases if c.case_id == "ildc_case_bail_granted")
    assert granted.source_dataset == "ildc"
    assert granted.court == "Supreme Court of India"
    assert granted.custody_duration_available is False
    assert granted.custody_duration_days is None


def test_load_ildc_raw_raises_on_missing_columns(tmp_path):
    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text("foo,bar\n1,2\n")
    import pytest
    with pytest.raises(ValueError):
        load_ildc_raw(str(bad_csv))


def test_ildc_to_unified_extracts_custody_duration_from_full_text():
    import pandas as pd

    df = pd.DataFrame(
        {
            "text": [
                "Application for regular bail under Section 439 CrPC. The appellant "
                "has been in custody for two years. " + "x" * 3000
                + " Bail is granted."
            ],
            "label": [1],
            "name": ["with_duration"],
        }
    )
    cases, _ = ildc_to_unified(df)
    assert cases[0].custody_duration_available is True
    assert cases[0].custody_duration_days == 730
