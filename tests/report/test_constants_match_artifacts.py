"""The report constants were copied by hand from saved results. When those results exist locally, check the copies.

Artifacts are not in the repository, so each check is skipped on a fresh clone.
"""
import json
from pathlib import Path

import pytest

from bail_auditor.report import constants as C

AW = Path(__file__).resolve().parents[2] / "artifacts" / "awsdata"


def _load(rel):
    path = AW / rel
    if not path.exists():
        pytest.skip(f"{rel} is not available locally")
    return json.loads(path.read_text(encoding="utf-8"))


def _summary(doc):
    rates = [row["adjusted_rate"] for row in doc["table"]]
    return {
        "adjusted_low": min(rates), "adjusted_high": max(rates),
        "spread_points": doc["spread"]["point"] * 100, "spread_low": doc["spread"]["ci_low"] * 100,
        "spread_high": doc["spread"]["ci_high"] * 100,
        "year_spread_low": doc["cluster"]["spread"]["ci_low"] * 100, "year_spread_high": doc["cluster"]["spread"]["ci_high"] * 100,
    }


def _check(constants, measured, keys, places):
    for key in keys:
        assert constants[key] == pytest.approx(measured[key], abs=0.5 * 10 ** -places[key]), key


def test_four_court_constants_match_the_saved_standardised_results():
    lenient = _summary(_load("standardized_v2_validated4_ruleB/standardized.json"))
    strict = _summary(_load("standardized_v2_validated4_ruleA/standardized.json"))
    _check(C.FOUR_COURTS, lenient, ("adjusted_low", "adjusted_high", "spread_points", "spread_low", "spread_high",
                                    "year_spread_low", "year_spread_high"),
           {"adjusted_low": 3, "adjusted_high": 3, "spread_points": 1, "spread_low": 1, "spread_high": 1,
            "year_spread_low": 1, "year_spread_high": 1})
    assert C.FOUR_COURTS["strict_spread_points"] == pytest.approx(strict["spread_points"], abs=0.05)


def test_selection_check_constants_match_the_saved_selection_result():
    doc = _load("selection/selection.json")
    courts = doc["courts"]
    assert C.SELECTION_CHECK["sampled_orders"] == sum(v["n_sample"] for v in courts.values())
    assert C.SELECTION_CHECK["second_reader_n"] == sum(v["second_reader"]["n"] for v in courts.values())
    assert C.SELECTION_CHECK["second_reader_agree"] == sum(v["second_reader"]["agree"] for v in courts.values())


def test_gap_sensitivity_constants_match_the_saved_variants():
    variants = {v["id"]: v for v in _load("sensitivity_v2/sensitivity.json")["variants"]}
    gaps = [v["gap_points"] for v in variants.values()]
    assert C.GAP_SENSITIVITY["range_low"] == pytest.approx(min(gaps), abs=0.05)
    assert C.GAP_SENSITIVITY["range_high"] == pytest.approx(max(gaps), abs=0.05)
    assert C.GAP_SENSITIVITY["jharkhand_recorded_only"] == pytest.approx(variants["7"]["rates"]["Jharkhand"] * 100, abs=0.05)
    assert C.GAP_SENSITIVITY["jharkhand_at_90"] == pytest.approx(variants["8"]["rates"]["Jharkhand"] * 100, abs=0.05)
    assert C.FOUR_COURTS["spread_points"] == pytest.approx(variants["1"]["gap_points"], abs=0.05)


def test_section_fix_constants_match_the_saved_reruns():
    def gap(rel):
        return _load(rel)["spread"]["point"] * 100
    assert C.SECTION_FIX["gap_before"] == pytest.approx(gap("standardized_v2_validated4_ruleB/standardized.json"), abs=0.05)
    assert C.SECTION_FIX["gap_after"] == pytest.approx(gap("standardized_v2_validated4_parser2_ruleB/standardized.json"), abs=0.05)
    assert C.SECTION_FIX["strict_before"] == pytest.approx(gap("standardized_v2_validated4_ruleA/standardized.json"), abs=0.05)
    assert C.SECTION_FIX["strict_after"] == pytest.approx(gap("standardized_v2_validated4_parser2_ruleA/standardized.json"), abs=0.05)
    main = gap("standardized_v2_validated4_ruleB/standardized.json") - gap("standardized_v2_validated4_parser2_ruleB/standardized.json")
    strict = gap("standardized_v2_validated4_ruleA/standardized.json") - gap("standardized_v2_validated4_parser2_ruleA/standardized.json")
    assert C.SECTION_FIX["main_shift"] == pytest.approx(abs(main), abs=0.005)
    assert C.SECTION_FIX["strict_shift"] == pytest.approx(abs(strict), abs=0.005)
    assert abs(main) < C.SECTION_FIX["line_points"] and abs(strict) < C.SECTION_FIX["line_points"]


def test_current_four_court_constants_match_the_corrected_reader_results():
    lenient = _summary(_load("standardized_v2_validated4_parser2_status1_ruleB/standardized.json"))
    strict = _summary(_load("standardized_v2_validated4_parser2_status1_ruleA/standardized.json"))
    _check(C.FOUR_COURTS_CURRENT, lenient, ("adjusted_low", "adjusted_high", "spread_points", "spread_low", "spread_high",
                                            "year_spread_low", "year_spread_high"),
           {"adjusted_low": 3, "adjusted_high": 3, "spread_points": 1, "spread_low": 1, "spread_high": 1,
            "year_spread_low": 1, "year_spread_high": 1})
    assert C.FOUR_COURTS_CURRENT["strict_spread_points"] == pytest.approx(strict["spread_points"], abs=0.05)
    assert C.FOUR_COURTS_CURRENT["orders"] == _load("standardized_v2_validated4_parser2_status1_ruleB/standardized.json")["n_eligible"]


def test_current_gap_sensitivity_constants_match_the_corrected_reader_run():
    doc = _load("sensitivity_v2_parser2_status1/sensitivity.json")
    variants = {v["id"]: v for v in doc["variants"]}
    gaps = [v["gap_points"] for v in variants.values()]
    assert C.GAP_SENSITIVITY_CURRENT["range_low"] == pytest.approx(min(gaps), abs=0.05)
    assert C.GAP_SENSITIVITY_CURRENT["range_high"] == pytest.approx(max(gaps), abs=0.05)
    assert C.GAP_SENSITIVITY_CURRENT["jharkhand_recorded_only"] == pytest.approx(variants["7"]["rates"]["Jharkhand"] * 100, abs=0.05)
    assert C.GAP_SENSITIVITY_CURRENT["jharkhand_at_90"] == pytest.approx(variants["8"]["rates"]["Jharkhand"] * 100, abs=0.05)
    assert C.FOUR_COURTS_CURRENT["spread_points"] == pytest.approx(variants["1"]["gap_points"], abs=0.05)
    # The row text says Jharkhand is the lowest court in variants 7 and 8, and Kerala in the ordinary mixes.
    assert variants["7"]["lowest"] == "Jharkhand" and variants["8"]["lowest"] == "Jharkhand"
    assert all(v["highest"] == "Allahabad" for v in variants.values())
    assert all(variants[i]["lowest"] == "Kerala" for i in ("1", "2", "3", "4", "5:Allahabad", "5:Jharkhand", "5:Kerala", "5:Uttarakhand", "6"))


def test_current_eight_court_constants_match_the_corrected_reader_result():
    doc = _load("standardized_v2_validated8_parser2_status1_ruleB/standardized.json")
    _check(C.EIGHT_COURTS_CURRENT, _summary(doc), ("adjusted_low", "adjusted_high", "spread_points", "spread_low", "spread_high",
                                                  "year_spread_low", "year_spread_high"),
           {"adjusted_low": 3, "adjusted_high": 3, "spread_points": 1, "spread_low": 1, "spread_high": 1,
            "year_spread_low": 1, "year_spread_high": 1})
    shares = [row["labelled_share"] for row in doc["table"]]
    assert C.EIGHT_COURTS_CURRENT["labelled_low"] == pytest.approx(min(shares), abs=0.0005)
    assert C.EIGHT_COURTS_CURRENT["labelled_high"] == pytest.approx(max(shares), abs=0.0005)


def test_ladder_assessment_constants_match_the_versioned_assessment():
    # the assessment is a committed package (assessments/), so this check runs on a clean checkout too
    doc = json.loads((Path(__file__).resolve().parents[2] / "assessments" / "ladder_v2_assessment_v1.json").read_text(encoding="utf-8"))
    assert C.LADDER_ASSESSMENT["numerical_gate"] is doc["numerical_gate"]
    assert C.LADDER_ASSESSMENT["data_validity_gate"] is doc["data_validity_gate"]
    assert C.LADDER_ASSESSMENT["assessment_version"] == doc["assessment_version"]
    assert doc["claim_allowed"] is False
