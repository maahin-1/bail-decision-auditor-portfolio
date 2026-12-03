import json

import pandas as pd

from bail_auditor.ibps.prepare import (EXCLUSION_REASONS, crime_type, has_free_text, ipc_section, load_ibps, prepare,
                                       primary_section, year_band, year_groups)


def raw(rows):
    return pd.DataFrame(rows, columns=["CNR", "bail_type", "outcome", "statutes", "past_criminal_record_exists"])


def row(cnr="KLHC010000012015", bail="regular-bail", outcome="bail granted", statutes=("302 IPC",), prior=False):
    return (cnr, bail, outcome, list(statutes), prior)


def test_ipc_section_repairs_scraper_artefacts_and_ignores_other_acts():
    assert ipc_section("302 IPC") == "302" and ipc_section("498A IPC") == "498A"
    assert ipc_section("506II IPC") == "506" and ipc_section("498AA IPC") == "498A"
    assert ipc_section("354KA IPC") == "354" and ipc_section("148AND IPC") == "148"
    assert ipc_section("438 CrPC") is None and ipc_section("20 ndps act, 1985") is None
    assert ipc_section("999 IPC") is None  # above the IPC maximum


def test_primary_section_prefers_the_most_severe_tier_then_the_lowest_number():
    assert primary_section(["323", "302", "34"]) == "302"
    assert primary_section(["420", "406"]) == "406"          # same tier: lower number
    assert primary_section(["323", "9999"]) == "323"          # unknown tier ranks last
    assert primary_section([]) is None


def test_crime_type_follows_the_fixed_precedence():
    assert crime_type(["20 ndps act, 1985", "302 IPC"], ["302"]) == "Narcotics"
    assert crime_type(["pocso act, 2012", "376 IPC"], ["376"]) == "Sexual Offense"
    assert crime_type(["the dowry prohibition act, 1961"], []) == "Dowry Harassment"
    assert crime_type(["dp act, 1961"], []) == "Dowry Harassment"
    assert crime_type(["66_c it act"], []) == "Cyber Crime"
    assert crime_type(["66_d pit act"], []) == "Others"       # PIT Act is not the IT Act
    assert crime_type(["302 IPC", "323 IPC"], ["302", "323"]) == "Murder"
    assert crime_type(["307 IPC"], ["307"]) == "Attempt to Murder"
    assert crime_type(["420 IPC"], ["420"]) == "Fraud or Cheating"
    assert crime_type(["323 IPC"], ["323"]) == "Others"       # hurt sections are not mapped
    assert crime_type(["the arms act, 1959"], []) == "Others"


def test_year_bands_match_the_spec():
    assert [year_band(y) for y in (2009, 2010, 2012, 2013, 2018, 2019, 2021, 2022)] == [
        "<2010", "2010-12", "2010-12", "2013-15", "2016-18", "2019-21", "2019-21", "2022+"]


def test_each_case_has_exactly_one_exclusion_reason_or_is_eligible():
    frame = raw([
        row(),                                                       # eligible
        row(cnr="BAD"),                                              # unparseable
        row(bail="interim-bail"),                                    # bail type
        row(outcome="withdrawn"),                                    # outcome
        row(statutes=("438 CrPC", "34 IPC")),                        # only procedural / auxiliary
        row(statutes=("438 CrPC", "the arms act, 1959")),            # special act only: kept as Others
        row(cnr="CGHC020000012019", bail="anticipatory-bail", outcome="bail not granted", prior=None),
    ])
    df, counts = prepare(frame)
    assert counts["total"] == 7 and counts["eligible"] == 3
    assert counts["excluded"] == {"unparseable_case_number": 1, "bail_type_not_regular_or_anticipatory": 1,
                                  "invalid_outcome": 1, "no_offense_information": 1}
    assert set(counts["excluded"]) == set(EXCLUSION_REASONS)
    assert sorted(df["region"]) == ["Chhattisgarh", "Kerala", "Kerala"]
    last = df[df["region"] == "Chhattisgarh"].iloc[0]
    assert (last["bail_type"], last["outcome_bin"], last["prior_cases"], last["filing_year"]) == (
        "Anticipatory", 0, "Unknown", 2019)


def test_prepared_frame_carries_no_free_text_or_case_number():
    df, _ = prepare(raw([row()]))
    assert not has_free_text(df)
    assert set(df.columns) == {"case_id", "region", "filing_year", "year_band", "bail_type", "outcome_bin",
                               "prior_cases", "crime_type", "offense_sections"}
    assert "KLHC" not in " ".join(df.astype(str).to_numpy().ravel())


def test_loader_drops_free_text_fields(tmp_path):
    path = tmp_path / "ibps.json"
    record = {"CNR": "KLHC010000012015", "bail_type": "regular-bail", "outcome": "bail granted",
              "statutes": ["302 IPC"], "past_criminal_record_exists": False,
              "case_details": "SECRET NAME", "reasoning": "SECRET REASON", "statute_details": ["x"],
              "health_condition": "SECRET HEALTH", "past_criminal_record_charges": "SECRET"}
    path.write_text(json.dumps([record]), encoding="utf-8")
    loaded = load_ibps(path)
    assert list(loaded.columns) == ["CNR", "bail_type", "outcome", "statutes", "past_criminal_record_exists"]
    assert "SECRET" not in loaded.astype(str).to_numpy().ravel().tolist().__str__()


def test_year_groups_extend_the_main_group():
    df, _ = prepare(raw([row()]))
    assert year_groups(df).iloc[0] == "Murder | Regular | year:2013-15"

