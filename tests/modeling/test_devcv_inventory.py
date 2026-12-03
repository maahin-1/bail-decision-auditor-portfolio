"""Historical-run inventory: states come from what is on disk, figures are read or verified, never reconstructed. Synthetic specs only."""
import json
from pathlib import Path

import pytest

from bail_auditor.modeling.devcv.inventory import InventoryError, build_inventory, write_inventory

ROOT = Path(__file__).resolve().parents[2]


def make(tmp_path, runs):
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"spec_version": "t", "rule": "r", "runs": runs}), encoding="utf-8")
    return spec


def test_states_follow_the_files_present_and_the_documents_that_verify(tmp_path):
    (tmp_path / "art").mkdir()
    (tmp_path / "art" / "result.json").write_text(json.dumps({"arms": {"x": {"macro_f1": 0.5}}}), encoding="utf-8")
    (tmp_path / "doc.md").write_text("The mean test macro-F1 was **0.674** against 0.715.", encoding="utf-8")
    spec = make(tmp_path, [
        {"run_id": "kept", "title": "t", "expected_artifacts": ["art/result.json"],
         "artifact_values": [{"artifact": "art/result.json", "key_path": "arms/x/macro_f1"},
                             {"artifact": "art/result.json", "key_path": "arms/x/absent"}]},
        {"run_id": "summary_only", "title": "t", "expected_artifacts": ["art/gone.json"],
         "documents": [{"path": "doc.md", "quote": "mean test macro-F1 was 0.674 against 0.715"}]},
        {"run_id": "missing", "title": "t", "expected_artifacts": ["art/gone.json"],
         "documents": [{"path": "doc.md", "quote": "a figure that the document does not contain"}]},
        {"run_id": "partial", "title": "t", "expected_artifacts": ["art/result.json", "art/gone.json"]},
    ])
    inv = build_inventory(spec, tmp_path)
    states = {r["run_id"]: r["evidence_state"] for r in inv["runs"]}
    assert states == {"kept": "artifact_available", "summary_only": "historical_summary_only", "missing": "missing", "partial": "partially_available"}
    assert inv["summary"] == {"artifact_available": 1, "partially_available": 1, "historical_summary_only": 1, "missing": 1}
    kept = inv["runs"][0]
    assert kept["expected_artifacts"][0]["sha256"] and kept["metrics_readable_from_artifact"] is False   # one declared value was not found
    assert kept["values_read_from_artifacts"][0]["value"] == 0.5 and kept["values_read_from_artifacts"][1]["found"] is False
    assert all(r["metrics_readable_from_artifact"] is False for r in inv["runs"][1:])
    assert "recomputed or reconstructed" in kept["not_recreated"]


def test_readable_means_every_declared_value_was_read_and_an_empty_directory_or_an_unread_artifact_does_not_count(tmp_path):
    (tmp_path / "art").mkdir()
    (tmp_path / "art" / "result.json").write_text(json.dumps({"m": 1}), encoding="utf-8")
    (tmp_path / "empty_dir").mkdir()
    (tmp_path / "full_dir").mkdir()
    (tmp_path / "full_dir" / "x.txt").write_text("x", encoding="utf-8")
    spec = make(tmp_path, [
        {"run_id": "readable", "title": "t", "expected_artifacts": ["art/result.json"], "artifact_values": [{"artifact": "art/result.json", "key_path": "m"}]},
        {"run_id": "present_but_nothing_read", "title": "t", "expected_artifacts": ["art/result.json"]},
        {"run_id": "empty_directory", "title": "t", "expected_artifacts": ["empty_dir"]},
        {"run_id": "directory_with_files", "title": "t", "expected_artifacts": ["full_dir"]}])
    runs = {r["run_id"]: r for r in build_inventory(spec, tmp_path)["runs"]}
    assert runs["readable"]["metrics_readable_from_artifact"] is True
    assert runs["present_but_nothing_read"]["evidence_state"] == "artifact_available" and runs["present_but_nothing_read"]["metrics_readable_from_artifact"] is False
    assert runs["empty_directory"]["expected_artifacts"][0]["present"] is False and runs["empty_directory"]["evidence_state"] == "missing"
    assert runs["directory_with_files"]["expected_artifacts"][0]["present"] is True and runs["directory_with_files"]["expected_artifacts"][0]["entries"] == 1


def test_a_summary_only_run_carries_no_figure_that_was_not_verified_in_a_document(tmp_path):
    (tmp_path / "doc.md").write_text("only this sentence exists", encoding="utf-8")
    spec = make(tmp_path, [{"run_id": "r", "title": "t", "expected_artifacts": ["gone.json"],
                            "documents": [{"path": "doc.md", "quote": "only this sentence exists"},
                                          {"path": "doc.md", "quote": "an invented 0.999 figure"}]}])
    run = build_inventory(spec, tmp_path)["runs"][0]
    assert run["evidence_state"] == "historical_summary_only" and run["values_read_from_artifacts"] == []
    assert [d["quote_verified_verbatim"] for d in run["documented_figures"]] == [True, False]


def test_a_malformed_specification_is_refused(tmp_path):
    with pytest.raises(InventoryError):
        build_inventory(make(tmp_path, []), tmp_path)
    with pytest.raises(InventoryError, match="unique"):
        build_inventory(make(tmp_path, [{"run_id": "a", "title": "t", "expected_artifacts": []}] * 2), tmp_path)


def test_the_inventory_is_written_as_json(tmp_path):
    inv = build_inventory(make(tmp_path, [{"run_id": "a", "title": "t", "expected_artifacts": ["x"]}]), tmp_path)
    write_inventory(inv, tmp_path / "out" / "inventory.json")
    assert json.loads((tmp_path / "out" / "inventory.json").read_text(encoding="utf-8"))["inventory_version"] == "historical_runs_inventory_v1"


def test_the_committed_specification_never_claims_a_replayable_run_whose_artifact_is_absent():
    inv = build_inventory(ROOT / "experiments" / "historical_runs_v1.json", ROOT)
    assert [r["run_id"] for r in inv["runs"]][0].startswith("phase2_inlegalbert")
    for run in inv["runs"]:
        absent = [a for a in run["expected_artifacts"] if not a["present"]]
        if absent:
            assert run["metrics_readable_from_artifact"] is False and run["evidence_state"] != "artifact_available"
        if run["evidence_state"] == "historical_summary_only":
            assert any(d["quote_verified_verbatim"] for d in run["documented_figures"])
        assert "not comparable with the development/cv benchmark" in (run["comparability"] or "").lower()
