import json
from pathlib import Path

import pytest

from bail_auditor.awsdata.assessments import ladder_assessment_v1, render, verify_package
from bail_auditor.awsdata.verdict import check_verdict, sha256_file

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "assessments" / "ladder_v2_assessment_v1.json"


def result(tail=0.984, bar=True):
    return {"bar_met": bar, "models": {"B_structured": {"macro_f1": 0.537}, "C_text_plus_structured": {"macro_f1": 0.81},
                                       "T_tail_control": {"macro_f1": tail}},
            "top_terms": {"granted": ["not inclined", "allowed"], "denied": ["dismissed as", "bail"]}}


def test_recipe_keeps_the_numerical_pass_but_denies_validity_and_the_claim():
    a = ladder_assessment_v1(result(), "ladder_v2.json", "abc")
    assert a["numerical_gate"] is True and a["data_validity_gate"] is False and a["claim_allowed"] is False
    assert check_verdict(a) == [] and len(a["validity_reasons"]) == 4
    assert "0.984" in a["validity_reasons"][0] and "allowed" in a["validity_reasons"][1]
    assert a["historical"]["numerical_pass_recorded_as"] == "bar_met"


def test_recipe_is_deterministic():
    assert render(ladder_assessment_v1(result(), "ladder_v2.json", "abc")) == render(ladder_assessment_v1(result(), "ladder_v2.json", "abc"))


def test_the_committed_package_is_a_consistent_not_valid_verdict():
    doc = json.loads(PACKAGE.read_text(encoding="utf-8"))
    assert check_verdict(doc) == []
    assert doc["numerical_gate"] is True and doc["data_validity_gate"] is False and doc["claim_allowed"] is False
    assert len(doc["source"]["sha256"]) == 64 and doc["source"]["file"] == "ladder_v2.json"


def test_verify_accepts_a_result_the_package_names_and_refuses_another(tmp_path):
    source = tmp_path / "ladder_v2.json"
    source.write_text(json.dumps(result()), encoding="utf-8")
    package = tmp_path / "package.json"
    package.write_text(render(ladder_assessment_v1(result(), "ladder_v2.json", sha256_file(source))), encoding="utf-8")
    assert verify_package(package, source) == []
    source.write_text(json.dumps(result(tail=0.5)), encoding="utf-8")
    assert "not the one the package names" in verify_package(package, source)[0]


def test_verify_detects_an_edited_package(tmp_path):
    source = tmp_path / "ladder_v2.json"
    source.write_text(json.dumps(result()), encoding="utf-8")
    package = tmp_path / "package.json"
    doc = ladder_assessment_v1(result(), "ladder_v2.json", sha256_file(source))
    doc["validity_reasons"][0] = "edited"
    package.write_text(render(doc), encoding="utf-8")
    assert "byte for byte" in verify_package(package, source)[0]


def test_the_package_reproduces_from_the_local_ladder_result_when_it_exists():
    source = ROOT / "artifacts" / "awsdata" / "ladder_v2.json"
    if not source.exists():
        pytest.skip("ladder_v2.json is not available locally")
    assert verify_package(PACKAGE, source) == []
