from bail_auditor.ingestion.schema import UnifiedCase, UNIFIED_COLUMNS


def test_to_row_joins_offense_sections_and_preserves_fields():
    case = UnifiedCase(
        case_id="bail1200_7",
        source_dataset="bail1200",
        offense_sections=["302 IPC", "34 IPC"],
        fact_summary="Accused allegedly assaulted the complainant.",
        court="Delhi High Court",
        outcome="bail_granted",
        custody_duration_available=False,
        custody_duration_days=None,
    )
    row = case.to_row()
    assert row["case_id"] == "bail1200_7"
    assert row["offense_sections"] == "302 IPC;34 IPC"
    assert row["outcome"] == "bail_granted"
    assert row["custody_duration_days"] is None
    assert list(row.keys()) == UNIFIED_COLUMNS


def test_to_row_handles_empty_offense_sections():
    case = UnifiedCase(
        case_id="ildc_case_1",
        source_dataset="ildc",
        offense_sections=[],
        fact_summary="Some case text.",
        court="Supreme Court of India",
        outcome="bail_denied",
        custody_duration_available=False,
        custody_duration_days=None,
    )
    assert case.to_row()["offense_sections"] == ""


def test_new_attribute_fields_default_to_none_and_are_in_row():
    case = UnifiedCase(
        case_id="ildc_1", source_dataset="ildc", offense_sections=[],
        fact_summary="t", court="Supreme Court of India", outcome="bail_denied",
        custody_duration_available=False,
    )
    row = case.to_row()
    for col in ("bail_type", "bail_cancellation_case", "crime_type", "prior_cases",
                "region", "special_laws", "decision_year"):
        assert col in UNIFIED_COLUMNS
        assert row[col] is None
    assert list(row.keys()) == UNIFIED_COLUMNS


def test_unified_columns_exclude_identifying_fields():
    for col in ("judge", "accused_name", "accused_gender", "case_title"):
        assert col not in UNIFIED_COLUMNS
