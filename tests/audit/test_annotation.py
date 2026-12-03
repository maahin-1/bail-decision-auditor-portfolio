import numpy as np
import pandas as pd

from bail_auditor.audit.annotation import CROSSWALK, check_annotations, section_matches


def test_section_matches_sections_and_integer_ranges():
    rule = {"ranges": [(378, 382)], "sections": ["304B"], "keywords": []}
    assert section_matches("380", rule) and section_matches("379A", rule)
    assert section_matches("304B", rule) and not section_matches("304", rule)
    assert not section_matches("420", rule)


def test_crosswalk_never_maps_murder_range_onto_dowry_death():
    assert not section_matches("304B", CROSSWALK["Murder"])
    assert section_matches("302", CROSSWALK["Murder"])


def _df():
    return pd.DataFrame({
        "case_id": ["a", "b", "c", "d", "e", "f"],
        "crime_type": ["Murder", "Murder", "Murder", "Narcotics", "Narcotics", "Others"],
        "region": ["X"] * 6, "court": ["C"] * 6,
        "offense_sections": ["302;34", "420", "", "", "", "302"],
        "special_laws": ["[]", "[]", "[]", "['NDPS Act Section 21']", "[]", "[]"],
    })


def test_summary_counts_checkable_and_consistent_and_skips_others():
    summary, mismatches = check_annotations(_df())
    s = summary.set_index("crime_type")
    assert "Others" not in s.index
    assert (s.loc["Murder", "n"], s.loc["Murder", "checkable"], s.loc["Murder", "consistent"]) == (3, 2, 1)
    assert abs(s.loc["Murder", "share_consistent"] - 0.5) < 1e-12
    assert (s.loc["Narcotics", "checkable"], s.loc["Narcotics", "consistent"]) == (1, 1)
    assert mismatches["case_id"].tolist() == ["b"]
    assert mismatches.loc[0, "ipc_sections_checked"] == "420"


def test_summary_share_is_nan_when_nothing_is_checkable():
    df = _df().iloc[[2]]
    summary, _ = check_annotations(df)
    assert np.isnan(summary.set_index("crime_type").loc["Murder", "share_consistent"])


def test_narcotics_is_validated_against_the_facts_text_not_the_empty_structured_fields():
    df = pd.DataFrame({
        "case_id": ["n1", "n2", "n3"], "crime_type": ["Narcotics"] * 3, "region": ["X"] * 3, "court": ["C"] * 3,
        "offense_sections": ["", "", ""], "special_laws": ["[]", "[]", "[]"],
        "fact_summary": ["Arrested with 6.7 grams of heroin.", "Recovered 20 kg ganja from a truck.",
                         "Accused of cheating a buyer."],
    })
    summary, mismatches = check_annotations(df)
    row = summary.set_index("crime_type").loc["Narcotics"]
    assert (row["n"], row["checkable"], row["consistent"]) == (3, 3, 2)
    assert mismatches["case_id"].tolist() == ["n3"]
