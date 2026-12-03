"""A numerical pass of the ladder must never reach a report as valid evidence (spec 2026-11-11, step 3)."""
import json

import pytest

from bail_auditor.awsdata.verdict import make_verdict, sha256_file
from bail_auditor.dashboard import bundle as B
from bail_auditor.dashboard.larger import LargerError, build_larger_view
from test_larger import write


def assessment(tmp_path, ladder_path, **over):
    doc = {"assessment_version": 1, "experiment": "ladder", "source": {"file": ladder_path.name, "sha256": sha256_file(ladder_path)},
           **make_verdict(True, False, ["the end of the order states its outcome"]), **over}
    path = tmp_path / "assessment.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def test_without_an_assessment_a_numerical_pass_is_not_evidence(tmp_path):
    s, l = write(tmp_path)
    ladder = build_larger_view(s, l)["ladder"]
    assert ladder["numerical_gate"] is True and ladder["data_validity_gate"] is None and ladder["claim_allowed"] is False
    assert "no validity assessment" in ladder["verdict"] and ladder["validity_reasons"]
    assert "bar_met" not in ladder


def test_an_assessment_that_fails_validity_keeps_the_numbers_and_blocks_the_claim(tmp_path):
    s, l = write(tmp_path)
    ladder = build_larger_view(s, l, ladder_assessment_path=assessment(tmp_path, l))["ladder"]
    assert ladder["numerical_gate"] is True and ladder["data_validity_gate"] is False and ladder["claim_allowed"] is False
    assert "not valid evidence" in ladder["verdict"] and ladder["assessment_version"] == 1
    assert ladder["models"][2]["macro_f1"] == pytest.approx(0.81)        # the historical scores are carried unchanged
    assert "bar_met" not in ladder


def test_only_a_pass_on_both_gates_is_described_as_allowed(tmp_path):
    s, l = write(tmp_path)
    path = assessment(tmp_path, l, **make_verdict(True, True, []))
    ladder = build_larger_view(s, l, ladder_assessment_path=path)["ladder"]
    assert ladder["claim_allowed"] is True and "supporting its interpretation" in ladder["verdict"]


def test_a_failed_numerical_gate_is_described_as_not_met(tmp_path):
    s, l = write(tmp_path)
    doc = json.loads(l.read_text(encoding="utf-8"))
    doc["bar_met"] = False
    l.write_text(json.dumps(doc), encoding="utf-8")
    path = assessment(tmp_path, l, **make_verdict(False, False, ["leakage"]))
    ladder = build_larger_view(s, l, ladder_assessment_path=path)["ladder"]
    assert ladder["numerical_gate"] is False and ladder["claim_allowed"] is False and "not met" in ladder["verdict"]


def test_an_assessment_written_for_another_version_of_the_result_is_refused(tmp_path):
    s, l = write(tmp_path)
    path = assessment(tmp_path, l)
    doc = json.loads(l.read_text(encoding="utf-8"))
    doc["test_grant_rate"] = 0.5
    l.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(LargerError, match="different version"):
        build_larger_view(s, l, ladder_assessment_path=path)


def test_a_forged_claim_in_an_assessment_is_refused(tmp_path):
    s, l = write(tmp_path)
    path = assessment(tmp_path, l, claim_allowed=True)
    with pytest.raises(LargerError, match="claim_allowed"):
        build_larger_view(s, l, ladder_assessment_path=path)


def test_the_bundle_check_refuses_a_ladder_block_that_reads_as_approval(inputs, tmp_path):
    s, l = write(tmp_path)
    bundle = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"],
                            larger=(s, l, None, None, None, None, None, assessment(tmp_path, l)))
    assert B.check_bundle(bundle) == []
    assert "larger/ladder_assessment.json" in bundle["meta"]["sources"]
    bundle["larger"]["ladder"]["claim_allowed"] = True                        # a numerical pass presented as valid evidence
    assert any("claim_allowed must be true only" in p for p in B.check_bundle(bundle))
    bundle["larger"]["ladder"]["claim_allowed"] = False
    bundle["larger"]["ladder"]["bar_met"] = True                              # the ambiguous key
    assert any("bar_met" in p for p in B.check_bundle(bundle))
