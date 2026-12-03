"""Development benchmark: protocol identity, artifact checksums, bundle manifest, registry and the committed-protocol rule. Synthetic only."""
import copy
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from sklearn.pipeline import Pipeline

from bail_auditor.modeling.devcv.artifacts import (ArtifactError, Registry, load_pipeline, manifest_of, save_pipeline, sha256_file, verify_manifest,
                                                   write_json)
from bail_auditor.modeling.devcv.models import build_pipeline
from bail_auditor.modeling.devcv.protocol import (ProtocolError, canonical_sha256, git_state, load_protocol, models_sha256, protocol_commit_state,
                                                  protocol_sha256, validate_protocol)

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL_FILE = ROOT / "experiments" / "dev_cv_bail1200_v1" / "protocol.json"
PROTOCOL = load_protocol(PROTOCOL_FILE)


def fitted():
    model = next(m for m in PROTOCOL["models"] if m["id"] == "B_word_tfidf_lr")
    return build_pipeline(model).fit(["custody was long here", "flight risk shown here", "custody was long again", "flight risk shown again"], [1, 0, 1, 0])


# ---- protocol identity ----------------------------------------------------------------------------------------------------------

def test_protocol_hash_is_of_the_content_so_key_order_whitespace_and_line_endings_do_not_change_it(tmp_path):
    shuffled = dict(reversed(list(PROTOCOL.items())))
    assert protocol_sha256(shuffled) == protocol_sha256(PROTOCOL)
    crlf = tmp_path / "p.json"
    crlf.write_bytes(json.dumps(PROTOCOL, indent=4).replace("\n", "\r\n").encode("utf-8"))
    assert protocol_sha256(load_protocol(crlf)) == protocol_sha256(PROTOCOL)


def test_any_edit_to_the_protocol_or_the_model_configuration_changes_its_hash():
    edited = copy.deepcopy(PROTOCOL)
    edited["folds"]["seed"] += 1
    assert protocol_sha256(edited) != protocol_sha256(PROTOCOL) and models_sha256(edited) == models_sha256(PROTOCOL)
    edited["models"][1]["classifier"]["max_iter"] += 1
    assert models_sha256(edited) != models_sha256(PROTOCOL)


def test_the_recorded_protocol_says_what_the_phase_requires():
    assert PROTOCOL["dataset"]["frame_mode"] == "validated" and PROTOCOL["dataset"]["admitted"]["bail_target_status"] == ["source_annotated"]
    assert [m["id"] for m in PROTOCOL["models"]] == ["A_constant_train_majority", "B_word_tfidf_lr", "C_char_word_lr"]
    assert PROTOCOL["folds"]["n_splits"] == 5 and PROTOCOL["metrics"]["primary"]["name"] == "macro_f1"
    assert "development/CV" in PROTOCOL["evaluation_label"] and any("not verified legal accuracy" in s for s in PROTOCOL["interpretation_limits"])
    assert any("facts-only" in s for s in PROTOCOL["interpretation_limits"]) and any("not a confidence interval" in s for s in PROTOCOL["interpretation_limits"])
    assert "1,200" in PROTOCOL["dataset"]["counts_policy"] and "does not require" in PROTOCOL["dataset"]["counts_policy"]


@pytest.mark.parametrize("mutate, message", [
    (lambda p: p["dataset"].update(frame_mode="historical"), "validated"),
    (lambda p: p["models"][1].update(complexity_rank=0), "complexity_rank"),
    (lambda p: p["models"][1].update(id="A_constant_train_majority"), "unique"),
    (lambda p: p["models"][1].update(family="transformer"), "family"),
    (lambda p: p["folds"].update(n_splits=1), "n_splits"),
    (lambda p: p["metrics"]["primary"].update(name="accuracy"), "macro_f1"),
    (lambda p: p["selection"].update(tie_tolerance=-1), "tie_tolerance"),
])
def test_a_malformed_protocol_is_refused(mutate, message):
    bad = copy.deepcopy(PROTOCOL)
    mutate(bad)
    with pytest.raises(ProtocolError, match=message):
        validate_protocol(bad)


# ---- saved artifacts: checksum gate ---------------------------------------------------------------------------------------------

def test_a_saved_pipeline_reloads_after_its_checksum_matches_and_predicts_the_same(tmp_path):
    pipe = fitted()
    entry = save_pipeline(pipe, tmp_path / "m.joblib", {"model_id": "B", "n_train": 4})
    sidecar = json.loads((tmp_path / "m.joblib.meta.json").read_text(encoding="utf-8"))
    assert sidecar["artifact_sha256"] == entry["sha256"] == sha256_file(tmp_path / "m.joblib") and sidecar["model_id"] == "B"
    again = load_pipeline(tmp_path / "m.joblib", entry["sha256"])
    assert isinstance(again, Pipeline)
    texts = ["custody was long", "flight risk"]
    assert again.predict(texts).tolist() == pipe.predict(texts).tolist()
    assert (again.predict_proba(texts) == pipe.predict_proba(texts)).all()


def test_a_modified_model_file_is_refused_before_it_is_loaded(tmp_path):
    entry = save_pipeline(fitted(), tmp_path / "m.joblib", {})
    data = bytearray((tmp_path / "m.joblib").read_bytes())
    data[len(data) // 2] ^= 0xFF
    (tmp_path / "m.joblib").write_bytes(bytes(data))
    with pytest.raises(ArtifactError, match="refusing to load"):
        load_pipeline(tmp_path / "m.joblib", entry["sha256"])


def test_a_wrong_expected_checksum_a_missing_file_and_a_mismatched_sidecar_are_refused(tmp_path):
    entry = save_pipeline(fitted(), tmp_path / "m.joblib", {})
    with pytest.raises(ArtifactError, match="refusing to load"):
        load_pipeline(tmp_path / "m.joblib", "0" * 64)
    with pytest.raises(ArtifactError, match="missing"):
        load_pipeline(tmp_path / "absent.joblib", entry["sha256"])
    meta = tmp_path / "m.joblib.meta.json"
    record = json.loads(meta.read_text(encoding="utf-8"))
    record["artifact_sha256"] = "f" * 64
    meta.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ArtifactError, match="sidecar"):
        load_pipeline(tmp_path / "m.joblib", entry["sha256"])
    meta.unlink()                                                              # a deleted sidecar is not a way around the gate
    with pytest.raises(ArtifactError, match="sidecar is missing"):
        load_pipeline(tmp_path / "m.joblib", entry["sha256"])


# ---- bundle manifest and registry -----------------------------------------------------------------------------------------------

def test_the_bundle_manifest_detects_a_changed_a_missing_and_an_unexpected_file(tmp_path):
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.txt").write_text("b", encoding="utf-8")
    entries = manifest_of(tmp_path)
    assert [e["path"] for e in entries] == ["a.txt", "sub/b.txt"] and verify_manifest(tmp_path, entries)["ok"]
    (tmp_path / "a.txt").write_text("changed", encoding="utf-8")
    (tmp_path / "sub" / "b.txt").unlink()
    (tmp_path / "extra.txt").write_text("x", encoding="utf-8")
    result = verify_manifest(tmp_path, entries)
    assert not result["ok"] and result["changed"] == ["a.txt"] and result["missing"] == ["sub/b.txt"] and result["unexpected"] == ["extra.txt"]


def test_the_registry_appends_refuses_a_repeat_and_refuses_a_foreign_file(tmp_path):
    registry = Registry(tmp_path / "registry.json")
    assert registry.load()["runs"] == []
    registry.add({"run_id": "r1", "champion": "B"})
    registry.add({"run_id": "r2", "champion": "C"})
    assert [r["run_id"] for r in registry.load()["runs"]] == ["r1", "r2"]
    with pytest.raises(ArtifactError, match="already registered"):
        registry.add({"run_id": "r1"})
    write_json(tmp_path / "other.json", {"schema": "something_else", "runs": []})
    with pytest.raises(ArtifactError, match="not a"):
        Registry(tmp_path / "other.json").load()


# ---- the protocol must be committed unchanged before a run -----------------------------------------------------------------------

def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)


@pytest.fixture
def repo(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git not available")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@example.invalid")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "experiments").mkdir()
    shutil.copy(PROTOCOL_FILE, tmp_path / "experiments" / "protocol.json")
    return tmp_path


def test_an_untracked_a_committed_and_a_modified_protocol_are_told_apart(repo):
    path = repo / "experiments" / "protocol.json"
    assert protocol_commit_state(path, repo)["tracked"] is False
    _git(repo, "add", "experiments/protocol.json")
    _git(repo, "commit", "-q", "-m", "protocol")
    state = protocol_commit_state(path, repo)
    assert state["tracked"] and state["unchanged_since_commit"] and state["first_commit"]
    edited = json.loads(path.read_text(encoding="utf-8"))
    edited["folds"]["seed"] = 1
    path.write_text(json.dumps(edited), encoding="utf-8")
    assert protocol_commit_state(path, repo)["unchanged_since_commit"] is False
    assert git_state(repo, ["experiments"])["clean_for_run"] is False and git_state(repo, ["experiments"])["changed_paths"] == ["experiments/protocol.json"]


def test_a_protocol_outside_the_repository_does_not_count_as_recorded(repo, tmp_path_factory):
    outside = tmp_path_factory.mktemp("elsewhere") / "protocol.json"
    shutil.copy(PROTOCOL_FILE, outside)
    state = protocol_commit_state(outside, repo)
    assert state["tracked"] is False and state["unchanged_since_commit"] is False
    assert canonical_sha256(PROTOCOL) == protocol_sha256(load_protocol(outside))
