import json

import pytest

from bail_auditor.awsdata.verdict import VerdictError, check_verdict, load_assessment, make_verdict, sha256_file


def test_a_claim_needs_both_gates():
    assert make_verdict(True, True, [])["claim_allowed"] is True
    assert make_verdict(False, True, [])["claim_allowed"] is False
    assert make_verdict(True, False, ["leakage"])["claim_allowed"] is False


def test_a_numerical_pass_with_a_failed_or_missing_validity_gate_never_allows_a_claim():
    failed = make_verdict(True, False, ["the end of the order states the outcome"])
    assert failed["numerical_gate"] is True and failed["data_validity_gate"] is False and failed["claim_allowed"] is False
    unassessed = make_verdict(True, None, ["no validity assessment recorded"])
    assert unassessed["claim_allowed"] is False


def test_a_failed_validity_gate_must_say_why():
    with pytest.raises(VerdictError):
        make_verdict(True, False, [])
    with pytest.raises(VerdictError):
        make_verdict(True, None, [])


def test_check_refuses_an_inconsistent_verdict_and_the_ambiguous_bar_met_key():
    bad = {"numerical_gate": True, "data_validity_gate": False, "claim_allowed": True, "validity_reasons": ["leak"]}
    assert any("claim_allowed must be true only" in p for p in check_verdict(bad))
    assert any("bar_met" in p for p in check_verdict({**make_verdict(True, False, ["x"]), "bar_met": True}))
    assert check_verdict({"numerical_gate": "yes", "data_validity_gate": False, "claim_allowed": False, "validity_reasons": ["x"]})


def write(tmp_path, **over):
    source = tmp_path / "result.json"
    source.write_text(json.dumps({"bar_met": True, "models": {}}), encoding="utf-8")
    doc = {"assessment_version": 1, "experiment": "x", "source": {"file": source.name, "sha256": sha256_file(source)},
           **make_verdict(True, False, ["contaminated"]), **over}
    path = tmp_path / "assessment.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path, source


def test_load_accepts_an_assessment_written_for_this_result(tmp_path):
    path, source = write(tmp_path)
    doc = load_assessment(path, source)
    assert doc["claim_allowed"] is False and doc["numerical_gate"] is True


def test_load_refuses_an_assessment_for_a_changed_result(tmp_path):
    path, source = write(tmp_path)
    source.write_text(json.dumps({"bar_met": True, "models": {"changed": 1}}), encoding="utf-8")
    with pytest.raises(VerdictError, match="different version"):
        load_assessment(path, source)


def test_load_refuses_a_numerical_gate_that_differs_from_the_original(tmp_path):
    path, source = write(tmp_path, numerical_gate=False, claim_allowed=False)
    with pytest.raises(VerdictError, match="does not match the original"):
        load_assessment(path, source)


def test_load_refuses_a_forged_claim(tmp_path):
    path, source = write(tmp_path, claim_allowed=True)
    with pytest.raises(VerdictError, match="claim_allowed"):
        load_assessment(path, source)
