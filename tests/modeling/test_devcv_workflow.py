"""Development benchmark end to end on a SYNTHETIC table: run, bundle, reload and replay, tamper detection, determinism and the CLI surface.
The scores these tests produce are properties of invented text and mean nothing."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from bail_auditor.modeling.devcv.artifacts import Registry, read_json
from bail_auditor.modeling.devcv.workflow import RunRefused, run_benchmark, verify_run
from frames import build_target_status_table

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL_FILE = ROOT / "experiments" / "dev_cv_bail1200_v1" / "protocol.json"
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.fixture(scope="module")
def table_file(tmp_path_factory):
    path = tmp_path_factory.mktemp("synth") / "targets.csv"
    build_target_status_table(n_bail=110, n_ildc=9, repeated_pairs=3, conflicting_pairs=1).to_csv(path, index=False)
    return path


def run(table_file, out, run_id="r1"):
    return run_benchmark(PROTOCOL_FILE, table_file, out, repo_root=ROOT, allow_uncommitted_protocol=True, run_id=run_id)


@pytest.fixture(scope="module")
def finished(table_file, tmp_path_factory):
    out = tmp_path_factory.mktemp("out") / "experiments"
    return run(table_file, out), out


def test_a_run_writes_the_whole_bundle_and_registers_it(finished):
    result, out = finished
    run_dir = Path(result["run_dir"])
    for name in ("run_manifest.json", "dataset_manifest.json", "fold_manifest.csv", "fold_summary.json", "predictions_oof.parquet", "metrics.json",
                 "selection.json", "verification.json", "error_analysis.json", "error_analysis.md", "MODEL_CARD.md", "REPRODUCE.txt",
                 "bundle_manifest.json"):
        assert (run_dir / name).is_file(), name
    assert {p.name for p in (run_dir / "plots").iterdir()} == {"fold_macro_f1.png", "confusion_matrices.png", "reliability.png"}
    runs = Registry(out / "registry.json").load()["runs"]
    assert len(runs) == 1 and runs[0]["run_id"] == "r1" and runs[0]["champion"] == result["selection"]["champion"]
    assert runs[0]["private"] is True and runs[0]["reload_checks_passed"] is True and runs[0]["evaluation_label"].startswith("development/CV")


def test_the_model_card_states_the_margin_against_the_fold_variation_and_the_limits(finished):
    card = (Path(finished[0]["run_dir"]) / "MODEL_CARD.md").read_text(encoding="utf-8")
    assert "Margin of the champion over" in card and "does not establish" in card and "not a confidence interval" in card
    assert "Not an untouched test" in card and "not verified legal accuracy" in card and "Selection and evaluation use the same folds" in card


def test_the_run_records_the_hashes_revision_environment_and_target_policy(finished):
    manifest = finished[0]["manifest"]
    assert len(manifest["protocol"]["sha256"]) == 64 and len(manifest["dataset"]["frame_sha256"]) == 64
    assert len(manifest["dataset"]["preprocessing_sha256"]) == 64 and len(manifest["folds"]["sha256"]) == 64 and len(manifest["models_config_sha256"]) == 64
    assert manifest["environment"]["scikit_learn"] and manifest["environment"]["gpu_used"] is False
    assert "hostname" not in json.dumps(manifest).lower()
    assert manifest["dataset"]["target_policy"]["mode"] == "validated" and manifest["protocol"]["run_allowed_without_commit"] is True
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    assert manifest["code"]["revision"] == head and len(manifest["code"]["source_files_sha256"]) == 64
    assert "src/bail_auditor/modeling/devcv/workflow.py" in manifest["code"]["source_files"]          # the code hash covers real files
    assert "scripts/run_dev_benchmark.py" in manifest["code"]["source_files"] and len(manifest["code"]["source_files"]) >= 10
    sidecar = read_json(Path(finished[0]["run_dir"]) / "models" / "final" / f"{finished[0]['selection']['champion']}.joblib.meta.json")
    for key in ("protocol_sha256", "models_config_sha256", "frame_sha256", "preprocessing_sha256", "folds_sha256", "artifact_sha256", "target_policy",
                "label_meaning", "fitted_parameters", "family", "environment", "code_files_sha256", "evaluation_label"):
        assert key in sidecar, key
    assert sidecar["note"].startswith("engineering check")


def test_quarantined_cases_appear_nowhere_in_the_bundle(finished):
    result, _ = finished
    run_dir = Path(result["run_dir"])
    assert result["dataset"]["rows_admitted"] == 114 and result["dataset"]["excluded_by_status"] == {"quarantined_inferred": 9}
    oof = pd.read_parquet(run_dir / "predictions_oof.parquet")
    assert not oof["case_id"].str.startswith("ildc").any() and oof["case_id"].nunique() == 114
    for batch in (run_dir / "eval_batches").rglob("*.parquet"):
        assert not pd.read_parquet(batch)["case_id"].str.startswith("ildc").any()
    assert not pd.read_csv(run_dir / "fold_manifest.csv")["case_id"].str.startswith("ildc").any()


def test_every_case_is_held_out_once_per_model_and_each_batch_holds_only_its_folds_cases(finished):
    result, _ = finished
    run_dir = Path(result["run_dir"])
    folds = pd.read_csv(run_dir / "fold_manifest.csv")
    oof = pd.read_parquet(run_dir / "predictions_oof.parquet")
    assert (oof.groupby("model_id")["case_id"].nunique() == 114).all() and not oof.duplicated(["model_id", "case_id"]).any()
    for model_id, entries in result["manifest"]["artifacts"]["fold_pipelines"].items():
        for e in entries:
            batch = pd.read_parquet(run_dir / e["eval_batch"])
            assert set(batch["case_id"]) == set(folds.loc[folds["fold"] == e["fold"], "case_id"])
    assert all(c["group_overlap"] == 0 and c["train_only_vocabulary"] for c in result["manifest"]["folds"]["checks"])


def test_each_fold_records_a_train_only_vocabulary_proof_and_the_constant_class_from_its_training_labels(finished):
    metrics = finished[0]["metrics"]["models"]
    for fold in metrics["B_word_tfidf_lr"]["per_fold"] + metrics["C_char_word_lr"]["per_fold"]:
        for name, proof in fold["train_only_check"].items():
            assert proof["vocabulary_terms_outside_training_texts"] == 0 and proof["heldout_only_terms_not_in_vocabulary"] > 0
    for fold in metrics["A_constant_train_majority"]["per_fold"]:
        assert fold["constant_class_from_training_labels"] in (0, 1) and fold["constant_baseline_accuracy"] == pytest.approx(fold["accuracy"])


def test_the_report_has_fold_sizes_class_counts_per_class_scores_confusion_timing_and_labelled_variation(finished):
    result = finished[0]
    fold_summary = read_json(Path(result["run_dir"]) / "fold_summary.json")["folds"]
    assert len(fold_summary) == 5 and all({"n_train", "n_heldout", "groups_heldout", "class_counts_heldout"} <= set(f) for f in fold_summary)
    for model_id, model in result["metrics"]["models"].items():
        assert len(model["per_fold"]) == 5 and "confusion" in model["pooled"] and model["timing"]["mean_fit_seconds"] >= 0
        assert {"bail_denied", "bail_granted"} == set(model["aggregate"]["per_class"]) and model["pooled"]["probability_note"].startswith("uncalibrated")
        assert "not a confidence interval" in model["aggregate"]["macro_f1"]["label"]
        assert all(f["predict_seconds"] >= 0 and f["fit_seconds"] >= 0 for f in model["per_fold"])
    assert result["selection"]["provisional"] is True and "development estimate" in result["selection"]["caveat"]
    assert "ci95" not in json.dumps(result["metrics"]).lower() and "interval" not in json.dumps(result["metrics"]["models"]).lower().replace(
        "not a confidence interval", "")


# ---- save / reload / replay: two distinct checks -----------------------------------------------------------------------------------

def test_every_evaluated_fold_pipeline_reloads_and_reproduces_its_saved_predictions(finished):
    check = finished[0]["verification"]["fold_pipeline_reload"]
    assert check["checked"] == 15 and check["all_match"]
    assert all(i["labels_identical"] and i["max_abs_probability_diff"] <= 1e-9 and i["matches_saved_oof_predictions"] for i in check["items"])


def test_the_final_pipeline_reproduces_its_own_recorded_batch_and_is_labelled_an_engineering_check(finished):
    replay = finished[0]["verification"]["final_pipeline_replay"]
    assert replay["match"] and replay["rows"] == 114 and "not evidence about unseen cases" in replay["note"]
    assert finished[0]["manifest"]["artifacts"]["final_pipeline"]["kind"] == "in-sample engineering replay batch"


def test_verify_run_from_the_files_alone_passes_on_an_untouched_bundle(finished):
    result = verify_run(finished[0]["run_dir"])
    assert result["all_checks_passed"] and result["bundle_integrity"]["ok"] and result["bundle_integrity"]["files"] > 40


@pytest.fixture
def copy_of_run(finished, tmp_path):
    target = tmp_path / "bundle"
    shutil.copytree(finished[0]["run_dir"], target)
    return target


def _flip_byte(path):
    data = bytearray(path.read_bytes())
    data[len(data) // 3] ^= 0x55
    path.write_bytes(bytes(data))


def test_a_tampered_fold_model_makes_the_bundle_fail_and_nothing_is_unpickled(copy_of_run, monkeypatch):
    from bail_auditor.modeling.devcv import workflow
    loads = []
    monkeypatch.setattr(workflow, "load_pipeline", lambda *a, **k: loads.append(a) or (_ for _ in ()).throw(AssertionError("must not load")))
    _flip_byte(copy_of_run / "models" / "fold_pipelines" / "B_word_tfidf_lr" / "fold2.joblib")
    result = verify_run(copy_of_run)
    assert loads == [] and not result["bundle_integrity"]["ok"] and result["all_checks_passed"] is False
    assert "models/fold_pipelines/B_word_tfidf_lr/fold2.joblib" in result["bundle_integrity"]["changed"]
    assert result["fold_pipeline_reload"]["all_match"] is False and result["final_pipeline_replay"]["match"] is False
    assert all("no model file was unpickled" in i["error"] for i in result["fold_pipeline_reload"]["items"])


def test_a_coordinated_rewrite_of_model_manifest_and_bundle_manifest_is_caught_by_the_registry_copy(copy_of_run, finished):
    import hashlib
    victim = copy_of_run / "models" / "fold_pipelines" / "B_word_tfidf_lr" / "fold2.joblib"
    _flip_byte(victim)
    manifest_path = copy_of_run / "run_manifest.json"
    manifest = read_json(manifest_path)
    for e in manifest["artifacts"]["fold_pipelines"]["B_word_tfidf_lr"]:
        if e["fold"] == 2:
            e["sha256"] = hashlib.sha256(victim.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    (copy_of_run / "models" / "fold_pipelines" / "B_word_tfidf_lr" / "fold2.joblib.meta.json").unlink()
    from bail_auditor.modeling.devcv.artifacts import manifest_of, write_json
    write_json(copy_of_run / "bundle_manifest.json", {"run_id": manifest["run_id"], "files": manifest_of(copy_of_run)})   # attacker fixes the manifest too
    registry = finished[1] / "registry.json"
    without_anchor = verify_run(copy_of_run)
    with_anchor = verify_run(copy_of_run, registry_path=registry)
    assert without_anchor["bundle_integrity"]["ok"] is True                    # the directory is self-consistent: only an outside copy can tell
    assert with_anchor["bundle_integrity"]["ok"] is False and with_anchor["bundle_integrity"]["registry_anchor"]["matches_registry_copy"] is False
    assert with_anchor["all_checks_passed"] is False and "no model file was unpickled" in with_anchor["fold_pipeline_reload"]["items"][0]["error"]


def test_an_untouched_bundle_matches_its_registry_copy(finished):
    result = verify_run(finished[0]["run_dir"], registry_path=finished[1] / "registry.json")
    assert result["all_checks_passed"] and result["bundle_integrity"]["registry_anchor"] == {"checked": True, "registered": True, "matches_registry_copy": True}


def test_a_tampered_fold_model_is_refused_by_its_checksum_even_when_the_bundle_check_is_skipped(copy_of_run):
    _flip_byte(copy_of_run / "models" / "fold_pipelines" / "B_word_tfidf_lr" / "fold2.joblib")
    result = verify_run(copy_of_run, check_bundle=False)                       # the run's own post-write check mode
    assert result["fold_pipeline_reload"]["all_match"] is False and result["final_pipeline_replay"]["match"] is True
    bad = [i for i in result["fold_pipeline_reload"]["items"] if not i["match"]]
    assert len(bad) == 1 and bad[0]["fold"] == 2 and "refusing to load" in bad[0]["error"]


def test_an_unloadable_pickle_is_recorded_as_a_failure_not_a_crash(copy_of_run):
    victim = copy_of_run / "models" / "fold_pipelines" / "A_constant_train_majority" / "fold0.joblib"
    victim.write_bytes(b"not a pickle at all")
    import hashlib
    manifest = read_json(copy_of_run / "run_manifest.json")
    for e in manifest["artifacts"]["fold_pipelines"]["A_constant_train_majority"]:
        if e["fold"] == 0:
            e["sha256"] = hashlib.sha256(victim.read_bytes()).hexdigest()
    (copy_of_run / "run_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    sidecar = copy_of_run / "models" / "fold_pipelines" / "A_constant_train_majority" / "fold0.joblib.meta.json"
    record = read_json(sidecar)
    record["artifact_sha256"] = hashlib.sha256(victim.read_bytes()).hexdigest()
    sidecar.write_text(json.dumps(record), encoding="utf-8")
    result = verify_run(copy_of_run, check_bundle=False)
    bad = [i for i in result["fold_pipeline_reload"]["items"] if not i["match"]]
    assert len(bad) == 1 and bad[0]["model"] == "A_constant_train_majority" and "error" in bad[0] and result["all_checks_passed"] is False


def test_a_fold_batch_that_holds_other_cases_than_its_folds_heldout_part_fails(copy_of_run):
    path = copy_of_run / "eval_batches" / "B_word_tfidf_lr" / "fold3.parquet"
    batch = pd.read_parquet(path).iloc[1:]                                       # one held-out case silently dropped
    batch.to_parquet(path, index=False)
    item = next(i for i in verify_run(copy_of_run, check_bundle=False)["fold_pipeline_reload"]["items"] if i["model"] == "B_word_tfidf_lr" and i["fold"] == 3)
    assert item["batch_is_exactly_the_folds_heldout_cases"] is False and item["match"] is False


def test_a_changed_recorded_prediction_is_caught_by_the_fold_replay(copy_of_run):
    path = copy_of_run / "eval_batches" / "B_word_tfidf_lr" / "fold1.parquet"
    batch = pd.read_parquet(path)
    batch.loc[0, "pred"] = 1 - int(batch.loc[0, "pred"])
    batch.to_parquet(path, index=False)
    item = next(i for i in verify_run(copy_of_run, check_bundle=False)["fold_pipeline_reload"]["items"] if i["model"] == "B_word_tfidf_lr" and i["fold"] == 1)
    assert item["match"] is False and item["labels_identical"] is False


def test_a_changed_final_batch_fails_only_the_final_check(copy_of_run):
    champion = read_json(copy_of_run / "run_manifest.json")["selection"]["champion"]
    path = copy_of_run / "eval_batches" / "final_refit" / f"{champion}_in_sample_replay.parquet"
    batch = pd.read_parquet(path)
    batch.loc[0, "p_granted"] = float(np.clip(batch.loc[0, "p_granted"] + 0.01, 0, 1))
    batch.to_parquet(path, index=False)
    result = verify_run(copy_of_run, check_bundle=False)
    assert result["fold_pipeline_reload"]["all_match"] is True and result["final_pipeline_replay"]["match"] is False
    assert result["final_pipeline_replay"]["probabilities_within_tolerance"] is False


def test_an_edited_fold_batch_that_still_matches_its_model_but_not_the_saved_oof_file_is_caught(copy_of_run):
    path = copy_of_run / "predictions_oof.parquet"
    oof = pd.read_parquet(path)
    row = oof.index[(oof["model_id"] == "C_char_word_lr") & (oof["fold"] == 0)][0]
    oof.loc[row, "pred"] = 1 - int(oof.loc[row, "pred"])
    oof.to_parquet(path, index=False)
    items = verify_run(copy_of_run, check_bundle=False)["fold_pipeline_reload"]["items"]
    item = next(i for i in items if i["model"] == "C_char_word_lr" and i["fold"] == 0)
    assert item["labels_identical"] is True and item["matches_saved_oof_predictions"] is False and item["match"] is False


# ---- determinism, refusals, surface ------------------------------------------------------------------------------------------------

def test_two_runs_on_the_same_data_give_identical_hashes_folds_and_predictions(table_file, finished, tmp_path):
    second = run(table_file, tmp_path / "again" / "experiments", run_id="r2")
    a, b = finished[0], second
    for key in ("frame_sha256", "preprocessing_sha256"):
        assert a["manifest"]["dataset"][key] == b["manifest"]["dataset"][key]
    assert a["manifest"]["folds"]["sha256"] == b["manifest"]["folds"]["sha256"] and a["manifest"]["models_config_sha256"] == b["manifest"]["models_config_sha256"]
    pa, pb = (pd.read_parquet(Path(r["run_dir"]) / "predictions_oof.parquet") for r in (a, b))
    assert pa.equals(pb)                                                       # identical labels and probabilities, run to run
    assert a["selection"]["champion"] == b["selection"]["champion"]
    assert a["manifest"]["artifacts"]["final_pipeline"]["sha256"] != "" and b["verification"]["final_pipeline_replay"]["match"]


def test_a_run_is_refused_unless_the_protocol_is_committed_unchanged(table_file, tmp_path):
    with pytest.raises(RunRefused, match="committed and unchanged"):
        run_benchmark(PROTOCOL_FILE, table_file, tmp_path / "o", repo_root=tmp_path)           # tmp_path is not a repository


def test_a_run_is_refused_when_the_code_differs_from_the_committed_revision(table_file, tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git not available")
    repo = tmp_path / "repo"
    (repo / "experiments" / "dev_cv_bail1200_v1").mkdir(parents=True)
    (repo / "src").mkdir()
    shutil.copy(PROTOCOL_FILE, repo / "experiments" / "dev_cv_bail1200_v1" / "protocol.json")
    (repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    for args in (("init", "-q"), ("config", "user.email", "t@example.invalid"), ("config", "user.name", "t"), ("add", "."), ("commit", "-q", "-m", "c")):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
    (repo / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")            # code changed after the commit
    with pytest.raises(RunRefused, match="differs from the committed revision"):
        run_benchmark(repo / "experiments" / "dev_cv_bail1200_v1" / "protocol.json", table_file, tmp_path / "o", repo_root=repo)
    assert not (tmp_path / "o").exists()                                        # nothing was written


def test_the_token_level_grouping_diagnostic_is_recorded_and_changes_no_fold(finished):
    diag = finished[0]["metrics"]["token_level_grouping_diagnostic"]
    assert diag["groups_under_protocol_key"] >= diag["groups_under_word_token_key"] and diag["additional_merges_if_punctuation_were_ignored"] >= 0
    assert "descriptive only" in diag["note"]


def test_a_run_directory_is_never_overwritten(table_file, tmp_path):
    out = tmp_path / "experiments"
    run(table_file, out, run_id="same")
    with pytest.raises(RunRefused, match="already exists"):
        run(table_file, out, run_id="same")


def test_the_cli_offers_run_verify_and_inventory_and_no_command_that_scores_text():
    import run_dev_benchmark
    with pytest.raises(SystemExit):
        run_dev_benchmark.main(["predict", "--text", "bail"])
    with pytest.raises(SystemExit):
        run_dev_benchmark.main(["score"])
    source = (ROOT / "scripts" / "run_dev_benchmark.py").read_text(encoding="utf-8")
    assert "add_parser(" in source and {"run", "verify", "inventory"} == set(
        part.split('"')[1] for line in source.splitlines() if "add_parser(" in line for part in [line.split("add_parser(")[1]])
