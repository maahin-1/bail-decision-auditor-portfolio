import math

import numpy as np
import pandas as pd
import pytest

from bail_auditor.dashboard.lookup import (ANY, BANDS, MIN_CELL, build_lookup, cell_key, custody_band,
                                           primary_section, wilson_interval)


def test_wilson_interval_matches_hand_values():
    low, high = wilson_interval(5, 10)
    assert low == pytest.approx(0.2366, abs=1e-3) and high == pytest.approx(0.7634, abs=1e-3)
    low, high = wilson_interval(0, 10)
    assert low == 0.0 and high == pytest.approx(0.2775, abs=1e-3)
    low, high = wilson_interval(10, 10)
    assert high == 1.0 and low == pytest.approx(0.7225, abs=1e-3)
    with pytest.raises(ValueError):
        wilson_interval(0, 0)
    with pytest.raises(ValueError):
        wilson_interval(11, 10)


def test_custody_band_boundaries_and_missing_values():
    assert custody_band(True, 182) == "under_6m" and custody_band(True, 183) == "6_12m"
    assert custody_band(True, 365) == "6_12m" and custody_band(True, 366) == "over_12m"
    assert custody_band(False, 100) == "not_recorded" and custody_band(True, float("nan")) == "not_recorded"
    assert custody_band(True, None) == "not_recorded"
    assert custody_band(float("nan"), 100) == "not_recorded" and custody_band(None, 100) == "not_recorded"
    assert set(BANDS) == {"under_6m", "6_12m", "over_12m", "not_recorded"}


def test_primary_section_skips_auxiliary_and_procedural_sections():
    assert primary_section("120B;420;467;34") == "420"          # conspiracy and common intention are not offences
    assert primary_section("161 IPC;165 IPC;161 IPC") == "161"   # "N IPC" form
    assert primary_section("439 CrPC;302") == "302"             # procedural sections are skipped
    assert primary_section("34;120B;149") is None
    assert primary_section("20 NDPS") is None                   # special-law sections are not IPC sections
    assert primary_section(float("nan")) is None and primary_section("") is None


def lookup_frame():
    rows = []
    # Court A, murder: 6 cases, 4 granted, custody recorded for 3.
    for i in range(6):
        rows.append(dict(case_id=f"a{i}", crime_type="Murder", court="Court A", offense_sections="302;34",
                         outcome="bail_granted" if i < 4 else "bail_denied", decision_year=2015 + i,
                         custody_duration_available=i < 3, custody_duration_days=100.0 if i < 3 else np.nan))
    # Court B, murder: only 3 cases (below the minimum on its own).
    for i in range(3):
        rows.append(dict(case_id=f"b{i}", crime_type="Murder", court="Court B", offense_sections="302",
                         outcome="bail_granted", decision_year=2020, custody_duration_available=False,
                         custody_duration_days=np.nan))
    # A case with no crime type (cannot be placed in a category).
    rows.append(dict(case_id="n0", crime_type=np.nan, court="Court A", offense_sections="302",
                     outcome="bail_granted", decision_year=2010, custody_duration_available=False,
                     custody_duration_days=np.nan))
    return pd.DataFrame(rows)


def test_cells_at_or_above_the_minimum_carry_figures_and_cases():
    lk = build_lookup(lookup_frame())
    assert lk["min_cell"] == MIN_CELL == 5
    cell = lk["cells"][cell_key("Murder", "Court A", ANY, ANY)]
    assert (cell["n"], cell["grants"]) == (6, 4)
    assert cell["low"] < 4 / 6 < cell["high"]
    listed = [lk["cases"][i] for i in cell["idx"]]
    assert sorted(c["id"] for c in listed) == [f"a{i}" for i in range(6)]
    assert set(listed[0]) == {"id", "court", "year", "outcome"} and listed[0]["outcome"] in ("granted", "denied")


def test_all_courts_cell_aggregates_and_excludes_cases_without_a_category():
    lk = build_lookup(lookup_frame())
    cell = lk["cells"][cell_key("Murder", ANY, ANY, ANY)]
    assert (cell["n"], cell["grants"]) == (9, 7)
    assert all(c["id"] != "n0" for c in lk["cases"])


def test_cells_under_the_minimum_are_absent_and_leak_nothing():
    lk = build_lookup(lookup_frame())
    assert cell_key("Murder", "Court B", ANY, ANY) not in lk["cells"]                  # 3 cases
    assert cell_key("Murder", "Court A", "under_6m", ANY) not in lk["cells"]           # 3 cases with a band
    assert cell_key("Murder", "Court A", "not_recorded", ANY) not in lk["cells"]       # 3 cases
    for key, cell in lk["cells"].items():
        assert cell["n"] >= MIN_CELL, key
    # The three Court B cases are listed because the all-courts cell is large enough, but their court is withheld,
    # so filtering the list by court cannot recover the size of the (category, court) group below the minimum.
    by_id = {c["id"]: c for c in lk["cases"]}
    assert {"b0", "b1", "b2"} <= set(by_id) and all(by_id[f"b{i}"]["court"] is None for i in range(3))
    assert all(by_id[f"a{i}"]["court"] == "Court A" for i in range(6))
    assert [k for k in lk["cells"] if k.split("|")[1] == "Court B"] == []
    assert sum(1 for c in lk["cases"] if c["court"] == "Court B") == 0


def test_section_and_band_dimensions():
    lk = build_lookup(lookup_frame())
    assert lk["cells"][cell_key("Murder", ANY, ANY, "302")]["n"] == 9
    assert lk["cells"][cell_key("Murder", "Court A", ANY, "302")]["n"] == 6
    assert cell_key("Murder", ANY, "under_6m", ANY) not in lk["cells"]               # only 3 cases with that band
    # "not recorded" (3 in A + 3 in B) would be shown, but 9 - 6 would give the hidden band's size, so it is withheld too
    assert cell_key("Murder", ANY, "not_recorded", ANY) not in lk["cells"]


def test_cases_without_an_ipc_section_count_only_under_any_section():
    df = lookup_frame()
    df.loc[df["case_id"].str.startswith("a"), "offense_sections"] = "34;120B"        # no substantive IPC section
    lk = build_lookup(df)
    assert cell_key("Murder", "Court A", ANY, ANY) in lk["cells"]
    assert not any(k.split("|")[3] != ANY and k.split("|")[1] == "Court A" for k in lk["cells"])
    assert cell_key("Murder", ANY, ANY, "302") not in lk["cells"]                     # only the 3 Court B cases left


def test_lookup_is_deterministic_and_has_only_allowed_case_fields():
    a, b = build_lookup(lookup_frame()), build_lookup(lookup_frame().sample(frac=1.0, random_state=1))
    assert a == b
    assert all(set(c) == {"id", "court", "year", "outcome"} for c in a["cases"])
    assert all(not (isinstance(c["year"], float) and math.isnan(c["year"])) for c in a["cases"])


def test_bad_inputs_are_refused():
    df = lookup_frame()
    with pytest.raises(ValueError, match="columns"):
        build_lookup(df.drop(columns=["court"]))
    with pytest.raises(ValueError, match="outcome"):
        build_lookup(df.assign(outcome="pending"))
    with pytest.raises(ValueError, match="separator"):
        build_lookup(df.assign(court="Court|A"))
    with pytest.raises(ValueError, match="separator"):
        build_lookup(df.assign(court=ANY))


def test_cases_without_a_court_or_category_are_counted_as_not_placed():
    df = lookup_frame()
    df.loc[df["case_id"] == "a0", "court"] = np.nan
    lk = build_lookup(df)
    assert lk["n_decided"] == len(df) and lk["n_placed"] == len(df) - 2    # a0 (no court) and n0 (no category)
    assert all(c["id"] != "a0" for c in lk["cases"])


def test_the_lookup_skips_every_section_the_audit_treats_as_auxiliary():
    from bail_auditor.audit.ipc import AUXILIARY
    for section in AUXILIARY:
        assert primary_section(f"{section};420") == "420"
    assert primary_section("35;120A;302") == "302"                # the lookup's own extra auxiliary sections still count


def _band_rows(prefix, band_counts, court="Court A"):
    rows = []
    for band, n in band_counts.items():
        for i in range(n):
            recorded = band != "not_recorded"
            days = {"under_6m": 100.0, "6_12m": 200.0, "over_12m": 400.0}.get(band, np.nan)
            rows.append(dict(case_id=f"{prefix}-{band}-{i}", crime_type="Murder", court=court, offense_sections="302",
                             outcome="bail_granted", decision_year=2020, custody_duration_available=recorded,
                             custody_duration_days=days))
    return pd.DataFrame(rows)


def _residuals(lk):
    """For every all-bands cell, the cases not inside any shown band cell of the same group."""
    out = {}
    for key, cell in lk["cells"].items():
        category, court, band, section = key.split(lk["separator"])
        if band != ANY:
            continue
        shown = set()
        for b in BANDS:
            child = lk["cells"].get(cell_key(category, court, b, section))
            if child:
                shown |= set(child["idx"])
        out[key] = len(set(cell["idx"]) - shown)
    return out


def test_a_small_leftover_band_cannot_be_recovered_by_subtracting_the_shown_bands():
    frame = _band_rows("x", {"under_6m": 6, "6_12m": 7, "not_recorded": 3})      # 3 cases sit in a band that is hidden
    lk = build_lookup(frame)
    assert all(r == 0 or r >= MIN_CELL for r in _residuals(lk).values())
    assert cell_key("Murder", "Court A", ANY, ANY) in lk["cells"]                  # the all-bands figure is kept


def test_nothing_is_dropped_when_every_band_is_shown_or_the_leftover_is_large():
    full = build_lookup(_band_rows("x", {"under_6m": 6, "6_12m": 7, "over_12m": 5, "not_recorded": 5}))
    assert {b for b in BANDS if cell_key("Murder", "Court A", b, ANY) in full["cells"]} == set(BANDS)
    big_leftover = build_lookup(_band_rows("y", {"under_6m": 6, "6_12m": 7, "not_recorded": 4, "over_12m": 4}))
    assert all(r == 0 or r >= MIN_CELL for r in _residuals(big_leftover).values())
