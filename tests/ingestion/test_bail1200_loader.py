import os

import pandas as pd
import pytest

from bail_auditor.ingestion.bail1200_loader import (
    bail1200_to_unified,
    load_bail1200_raw,
)

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "bail1200_sample.csv")


def test_load_bail1200_raw_loads_every_row():
    df = load_bail1200_raw(FIXTURE)
    assert len(df) == 5


def test_bail1200_to_unified_normalizes_outcome_and_sections():
    df = load_bail1200_raw(FIXTURE)
    cases = bail1200_to_unified(df)
    assert len(cases) == 5
    by_id = {c.case_id: c for c in cases}

    granted = by_id["bail1200_101"]
    assert granted.outcome == "bail_granted"
    assert granted.offense_sections == ["302", "34"]
    assert granted.source_dataset == "bail1200"
    assert granted.custody_duration_available is False
    assert granted.custody_duration_days is None

    denied = by_id["bail1200_102"]
    assert denied.outcome == "bail_denied"

    rejected = by_id["bail1200_103"]
    assert rejected.outcome == "bail_denied"

    slash_sections = by_id["bail1200_104"]
    assert slash_sections.offense_sections == ["498A", "34"]

    stringified_list_sections = by_id["bail1200_105"]
    assert stringified_list_sections.offense_sections == ["120B", "121", "121A"]
    assert stringified_list_sections.outcome == "bail_granted"


def test_bail1200_to_unified_raises_on_unrecognized_outcome():
    df = pd.DataFrame(
        [
            {
                "case_id": 1,
                "court": "X",
                "ipc_sections": "302",
                "bail_outcome": "pending",
                "facts": "...",
            }
        ]
    )
    with pytest.raises(ValueError):
        bail1200_to_unified(df)


def test_load_bail1200_raw_raises_on_missing_columns(tmp_path):
    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text("foo,bar\n1,2\n")
    with pytest.raises(ValueError):
        load_bail1200_raw(str(bad_csv))


def test_bail1200_to_unified_extracts_custody_from_text_fields_and_judgment_date():
    df = pd.DataFrame(
        {
            "case_id": [201, 202, 203],
            "court": ["Delhi High Court"] * 3,
            "ipc_sections": ["302", "420", "376"],
            "bail_outcome": ["Granted", "Granted", "Rejected"],
            "facts": [
                "The applicant has been in custody since 04.09.2020.",
                "The applicant is accused of cheating.",
                "No duration is mentioned here.",
            ],
            "judgment_reason": [
                "Bail granted.",
                "Having spent 8 months in custody, bail is warranted.",
                "Bail denied.",
            ],
            "summary": ["", "", ""],
            "date": ["2021-08-11", "2022-01-01", "2022-01-01"],
        }
    )
    by_id = {c.case_id: c for c in bail1200_to_unified(df)}
    assert by_id["bail1200_201"].custody_duration_days == 341
    assert by_id["bail1200_202"].custody_duration_days == 240
    assert by_id["bail1200_202"].custody_duration_available is True
    assert by_id["bail1200_203"].custody_duration_available is False
    assert by_id["bail1200_203"].custody_duration_days is None
    # the judgment's reasoning is read for extraction but never copied into model input
    assert "Having spent" not in by_id["bail1200_202"].fact_summary


def test_bail1200_to_unified_carries_legal_attributes():
    df = pd.DataFrame(
        {
            "case_id": [301, 302],
            "court": ["Delhi High Court", "Patna High Court"],
            "ipc_sections": ["302", "420"],
            "bail_outcome": ["Granted", "Rejected"],
            "facts": ["a", "b"],
            "date": ["2021-08-11", "not a date"],
            "bail_type": ["Regular", " Anticipatory "],
            "bail_cancellation_case": [False, True],
            "crime_type": ["Murder", "Fraud or Cheating"],
            "prior_cases": ["Yes", None],
            "region": ["Delhi", "Bihar"],
            "special_laws": ["[]", "['NDPS Act Section 21']"],
            "judge": ["Justice X", "Justice Y"],
            "accused_name": ["A", "B"],
        }
    )
    by_id = {c.case_id: c for c in bail1200_to_unified(df)}
    a, b = by_id["bail1200_301"], by_id["bail1200_302"]
    assert (a.bail_type, a.bail_cancellation_case, a.crime_type) == ("Regular", False, "Murder")
    assert (a.prior_cases, a.region, a.special_laws, a.decision_year) == ("Yes", "Delhi", "[]", 2021)
    assert b.bail_type == "Anticipatory"
    assert b.bail_cancellation_case is True
    assert b.prior_cases is None
    assert b.decision_year is None
    assert not hasattr(a, "judge") and not hasattr(a, "accused_name")


def test_bail1200_to_unified_attributes_are_none_when_raw_columns_missing():
    cases = bail1200_to_unified(load_bail1200_raw(FIXTURE))
    for c in cases:
        assert c.bail_type is None and c.crime_type is None and c.region is None
        assert c.bail_cancellation_case is None and c.decision_year is None
