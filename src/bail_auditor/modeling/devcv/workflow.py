"""Run the development/CV experiment end to end, and verify a finished bundle.

run_benchmark: protocol check -> admit data -> grouped folds -> fit/evaluate every model in every fold (train-only fits asserted) ->
selection -> final refit of the champion -> save every evaluated fold pipeline and the final pipeline -> reload checks -> error analysis,
plots, model card -> bundle manifest -> registry entry.
verify_run: the reload and replay checks again, from the files alone.

Nothing here scores arbitrary text: the only inputs a replay reads are the evaluation batches the run itself wrote.
"""
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..metrics import train_majority_class
from . import report
from .artifacts import (ArtifactError, Registry, environment_record, load_pipeline, manifest_of, read_json, save_pipeline, sha256_file,
                        verify_manifest, write_json)
from .data import admit_frame
from .diagnostics import nearest_training_similarity, related_matter_sharing, similarity_summary, token_key_overlap
from .folds import check_folds, folds_sha256, make_folds
from .models import assert_fitted_on_training_only, build_pipeline, describe_pipeline, timed_fit, timed_predict
from .protocol import canonical_sha256, git_state, load_protocol, models_sha256, protocol_commit_state, protocol_sha256
from .scoring import aggregate_folds, fold_metrics, pooled_metrics, select_champion

REPO_ROOT = Path(__file__).resolve().parents[4]
CODE_GLOBS = ("src/bail_auditor/modeling/devcv/*.py", "src/bail_auditor/modeling/prepare.py", "src/bail_auditor/modeling/metrics.py",
              "src/bail_auditor/modeling/baselines.py", "src/bail_auditor/ingestion/target_status.py", "scripts/run_dev_benchmark.py")
TRACKED_PATHS = ("src", "scripts", "experiments", "requirements-benchmark-cpu.txt")
PROBABILITY_TOLERANCE = 1e-9
ENGINEERING_NOTE = ("engineering check on in-sample data: it shows that a saved pipeline reloads and reproduces its own recorded output; "
                    "it is not evidence about unseen cases")


class RunRefused(RuntimeError):
    """A precondition of the protocol failed (for instance the protocol file is not committed unchanged)."""


def code_files_sha256(repo_root=REPO_ROOT) -> dict:
    repo_root = Path(repo_root)
    files = sorted({p for pattern in CODE_GLOBS for p in repo_root.glob(pattern) if p.is_file()})
    per_file = {p.relative_to(repo_root).as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in files}
    return {"files": per_file, "sha256": canonical_sha256(per_file)}


def _rel(path, repo_root) -> str:
    try:
        return Path(path).resolve().relative_to(Path(repo_root).resolve()).as_posix()
    except ValueError:
        return Path(path).name


def _ids_sha256(ids) -> str:
    return canonical_sha256(sorted(str(i) for i in ids))


def run_benchmark(protocol_path, table_path, out_root, *, repo_root=REPO_ROOT, raw_table_path=None, allow_uncommitted_protocol=False,
                  run_id=None) -> dict:
    repo_root = Path(repo_root)
    protocol = load_protocol(protocol_path)
    proto_sha = protocol_sha256(protocol)
    commit_state = protocol_commit_state(protocol_path, repo_root)
    if not (commit_state["tracked"] and commit_state["unchanged_since_commit"]) and not allow_uncommitted_protocol:
        raise RunRefused("the protocol file must be committed and unchanged before a run, so that it is recorded before its results "
                         f"({commit_state})")
    git = git_state(repo_root, TRACKED_PATHS)
    if git["clean_for_run"] is False and not allow_uncommitted_protocol:
        raise RunRefused(f"the code differs from the committed revision ({git['changed_paths']}); commit it first so the recorded revision "
                         "names the code that ran")
    code = code_files_sha256(repo_root)
    started = datetime.now(timezone.utc)
    pid = protocol["protocol_id"]
    run_id = run_id or f"{pid}-{started.strftime('%Y%m%dT%H%M%SZ')}-{proto_sha[:8]}"
    run_dir = Path(out_root) / pid / run_id
    if run_dir.exists():
        raise RunRefused(f"{run_dir} already exists; a run directory is never overwritten")
    run_dir.mkdir(parents=True)

    table = pd.read_csv(table_path)
    table_sha = sha256_file(table_path)
    frame, meta, dataset = admit_frame(table, protocol)
    dataset["table"] = {"path": _rel(table_path, repo_root), "sha256": table_sha}
    dataset["observation_note"] = "counts are recorded from the table at run time; the protocol does not require any earlier count"
    fold_cfg = protocol["folds"]
    n_splits, fold_seed = int(fold_cfg["n_splits"]), int(fold_cfg["seed"])
    folds = make_folds(frame, n_splits, fold_seed, bool(fold_cfg["shuffle"]))
    fold_summary = check_folds(frame, folds, n_splits)
    fold_hash = folds_sha256(folds, n_splits, fold_seed)
    config_hash = models_sha256(protocol)
    bins = int(protocol["metrics"]["reliability_bins"])
    threshold = float(protocol["grouping"]["related_matter_controls"]["near_duplicate_similarity_threshold"])
    env = environment_record()

    provenance = {"protocol_sha256": proto_sha, "models_config_sha256": config_hash, "table_sha256": table_sha,
                  "frame_sha256": dataset["frame_sha256"], "preprocessing_sha256": dataset["preprocessing_sha256"],
                  "folds_sha256": fold_hash, "code_revision": git["revision"], "code_files_sha256": code["sha256"],
                  "environment": env, "target_policy": dataset["target_policy"],
                  "label_meaning": protocol["dataset"]["target"]["meaning"], "evaluation_label": protocol["evaluation_label"]}

    nn_similarity = {}
    near_dup = []
    oof_parts, metrics_models, fold_artifacts, checks = [], {}, {}, []
    for k in range(n_splits):
        held_ids = set(folds.loc[folds["fold"] == k, "case_id"])
        held = frame[frame["case_id"].isin(held_ids)]
        train = frame[~frame["case_id"].isin(held_ids)]
        sims = nearest_training_similarity(train["text"], held["text"])
        nn_similarity.update(dict(zip(held["case_id"], sims)))
        near_dup.append({"fold": k, **similarity_summary(sims, threshold)})

    for model in protocol["models"]:
        mid = model["id"]
        per_fold, artifacts = [], []
        for k in range(n_splits):
            held_ids = set(folds.loc[folds["fold"] == k, "case_id"])
            held = frame[frame["case_id"].isin(held_ids)].reset_index(drop=True)
            train = frame[~frame["case_id"].isin(held_ids)].reset_index(drop=True)
            pipe = build_pipeline(model)
            fit_seconds = timed_fit(pipe, train["text"], train["label"])
            train_only = assert_fitted_on_training_only(pipe, train["text"], held["text"])
            pred, p1, predict_seconds = timed_predict(pipe, held["text"])
            majority = int(train_majority_class(train["label"]))
            metrics = fold_metrics(held["label"], pred, p1, majority, bins)
            metrics.update({"fold": k, "fit_seconds": fit_seconds, "predict_seconds": predict_seconds,
                            "docs_per_second": float(len(held) / predict_seconds) if predict_seconds > 0 else None,
                            "n_train": int(len(train)), "constant_class_from_training_labels": majority,
                            "train_only_check": train_only})
            per_fold.append(metrics)
            batch_path = run_dir / "eval_batches" / mid / f"fold{k}.parquet"
            batch_path.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame({"case_id": held["case_id"], "text": held["text"], "pred": pred, "p_granted": p1}).to_parquet(batch_path, index=False)
            entry = save_pipeline(pipe, run_dir / "models" / "fold_pipelines" / mid / f"fold{k}.joblib", {
                **provenance, "kind": "evaluated_fold_pipeline", "model_id": mid, "family": model["family"], "fold": k,
                "train_case_ids_sha256": _ids_sha256(train["case_id"]), "heldout_case_ids_sha256": _ids_sha256(held["case_id"]),
                "n_train": int(len(train)), "fitted_parameters": describe_pipeline(pipe)})
            artifacts.append({"fold": k, "path": f"models/fold_pipelines/{mid}/fold{k}.joblib", "sha256": entry["sha256"],
                              "bytes": entry["bytes"], "eval_batch": f"eval_batches/{mid}/fold{k}.parquet",
                              "eval_batch_sha256": sha256_file(batch_path)})
            oof_parts.append(pd.DataFrame({"case_id": held["case_id"], "fold": k, "model_id": mid, "label": held["label"].to_numpy(),
                                           "pred": pred, "p_granted": p1}))
            checks.append({"model": mid, "fold": k, "group_overlap": 0, "train_only_vocabulary": True})
        fold_artifacts[mid] = artifacts
        metrics_models[mid] = {"family": model["family"], "complexity_rank": model["complexity_rank"], "per_fold": per_fold,
                               "aggregate": aggregate_folds(per_fold)}

    oof = pd.concat(oof_parts, ignore_index=True).sort_values(["model_id", "case_id"]).reset_index(drop=True)
    for mid, entry in metrics_models.items():
        part = oof[oof["model_id"] == mid]
        entry["pooled"] = pooled_metrics(part["label"], part["pred"], part["p_granted"], bins)
        fits = [f["fit_seconds"] for f in entry["per_fold"]]
        preds = [f["predict_seconds"] for f in entry["per_fold"]]
        entry["timing"] = {"mean_fit_seconds": float(np.mean(fits)), "mean_predict_seconds_per_fold": float(np.mean(preds)),
                           "mean_docs_per_second": float(np.mean([f["docs_per_second"] for f in entry["per_fold"] if f["docs_per_second"]])),
                           "note": "wall-clock on one CPU machine; indicative only"}
    oof.to_parquet(run_dir / "predictions_oof.parquet", index=False)

    selection = select_champion(
        {m: {"mean_macro_f1": v["aggregate"]["macro_f1"]["mean"], "mean_log_loss": v["aggregate"]["log_loss"]["mean"],
             "complexity_rank": v["complexity_rank"]} for m, v in metrics_models.items()},
        float(protocol["selection"]["tie_tolerance"]))
    champion = selection["champion"]

    # final refit of the champion on all admitted data, and its recorded engineering batch (before it is ever saved or reloaded)
    champion_cfg = next(m for m in protocol["models"] if m["id"] == champion)
    final = build_pipeline(champion_cfg)
    final_fit_seconds = timed_fit(final, frame["text"], frame["label"])
    final_pred, final_p1, final_predict_seconds = timed_predict(final, frame["text"])
    final_batch = run_dir / "eval_batches" / "final_refit" / f"{champion}_in_sample_replay.parquet"
    final_batch.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"case_id": frame["case_id"], "text": frame["text"], "pred": final_pred, "p_granted": final_p1}).to_parquet(final_batch, index=False)
    final_entry = save_pipeline(final, run_dir / "models" / "final" / f"{champion}.joblib", {
        **provenance, "kind": "final_refit_on_all_admitted_development_data", "model_id": champion, "family": champion_cfg["family"],
        "train_case_ids_sha256": _ids_sha256(frame["case_id"]), "n_train": int(len(frame)), "fitted_parameters": describe_pipeline(final),
        "note": ENGINEERING_NOTE})
    final_artifact = {"model": champion, "path": f"models/final/{champion}.joblib", "sha256": final_entry["sha256"],
                      "bytes": final_entry["bytes"], "replay_batch": f"eval_batches/final_refit/{champion}_in_sample_replay.parquet",
                      "replay_batch_sha256": sha256_file(final_batch), "fit_seconds": final_fit_seconds,
                      "predict_seconds": final_predict_seconds, "n_rows": int(len(frame)), "kind": "in-sample engineering replay batch"}

    # files
    folds.to_csv(run_dir / "fold_manifest.csv", index=False)
    write_json(run_dir / "fold_summary.json", {"scheme": fold_cfg["scheme"], "n_splits": n_splits, "seed": fold_seed,
                                               "folds_sha256": fold_hash, "folds": fold_summary,
                                               "sklearn_version": env["scikit_learn"],
                                               "note": "assignment can differ under another scikit-learn version"})
    raw_diag = {"available": False}
    if raw_table_path and Path(raw_table_path).is_file():
        raw_diag = {"available": True, "raw_table": {"path": _rel(raw_table_path, repo_root), "sha256": sha256_file(raw_table_path)},
                    **related_matter_sharing(folds, pd.read_csv(raw_table_path))}
    metrics_doc = {"protocol_id": pid, "evaluation_label": protocol["evaluation_label"], "primary_metric": protocol["metrics"]["primary"],
                   "models": metrics_models, "near_duplicate_diagnostic": {"representation": protocol["grouping"]["related_matter_controls"]
                                                                          ["near_duplicate_representation"], "per_fold": near_dup},
                   "related_matter_diagnostic": raw_diag, "token_level_grouping_diagnostic": token_key_overlap(frame, folds),
                   "interpretation": protocol["interpretation_limits"]}
    write_json(run_dir / "metrics.json", metrics_doc)
    write_json(run_dir / "selection.json", {**selection, "rule": protocol["selection"]["rule"]})
    write_json(run_dir / "dataset_manifest.json", dataset)
    analysis = report.error_analysis(oof, meta, pd.Series(nn_similarity), champion, final, threshold)
    write_json(run_dir / "error_analysis.json", analysis)
    (run_dir / "error_analysis.md").write_text(report.error_analysis_markdown(analysis), encoding="utf-8")
    plots = report.make_plots(metrics_doc, run_dir / "plots")

    finished = datetime.now(timezone.utc)
    manifest = {
        "run_id": run_id, "status": "completed", "started_utc": started.isoformat(), "finished_utc": finished.isoformat(),
        "protocol": {"id": pid, "sha256": proto_sha, "path": _rel(protocol_path, repo_root), "commit_state": commit_state,
                     "run_allowed_without_commit": bool(allow_uncommitted_protocol)},
        "code": {"revision": git["revision"], "clean_for_run": git["clean_for_run"], "changed_paths": git["changed_paths"],
                 "source_files_sha256": code["sha256"], "source_files": code["files"]},
        "environment": env,
        "dataset": {"table": dataset["table"], "frame_sha256": dataset["frame_sha256"], "preprocessing_sha256": dataset["preprocessing_sha256"],
                    "rows_admitted": dataset["rows_admitted"], "target_policy": dataset["target_policy"]},
        "folds": {"n_splits": n_splits, "seed": fold_seed, "sha256": fold_hash, "checks": checks},
        "models_config_sha256": config_hash,
        "artifacts": {"fold_pipelines": fold_artifacts, "final_pipeline": final_artifact},
        "selection": {"champion": champion, "provisional": True},
        "plots": plots,
    }
    write_json(run_dir / "run_manifest.json", manifest)

    verification = verify_run(run_dir, check_bundle=False)
    write_json(run_dir / "verification.json", verification)
    (run_dir / "MODEL_CARD.md").write_text(report.model_card(manifest, metrics_doc, selection, verification, dataset), encoding="utf-8")
    (run_dir / "REPRODUCE.txt").write_text(report.reproduce_text(manifest, _rel(table_path, repo_root),
                                                                 _rel(raw_table_path, repo_root) if raw_table_path else None), encoding="utf-8")
    bundle = manifest_of(run_dir)
    write_json(run_dir / "bundle_manifest.json", {"run_id": run_id, "files": bundle})
    Registry(Path(out_root) / "registry.json").add({
        "run_id": run_id, "protocol_id": pid, "protocol_sha256": proto_sha, "evaluation_label": protocol["evaluation_label"],
        "kind": "development_cv", "created_utc": finished.isoformat(), "code_revision": git["revision"], "code_clean_for_run": git["clean_for_run"],
        "dataset_frame_sha256": dataset["frame_sha256"], "folds_sha256": fold_hash, "models_config_sha256": config_hash,
        "champion": champion,
        "champion_mean_macro_f1": next(r["mean_macro_f1"] for r in selection["ranking"] if r["model"] == champion),
        "reload_checks_passed": bool(verification["fold_pipeline_reload"]["all_match"] and verification["final_pipeline_replay"]["match"]),
        "bundle_manifest_sha256": sha256_file(run_dir / "bundle_manifest.json"), "bundle_files": len(bundle),
        "path": _rel(run_dir, repo_root), "private": True})
    return {"run_dir": str(run_dir), "manifest": manifest, "metrics": metrics_doc, "selection": selection, "verification": verification,
            "dataset": dataset}


def _replay(run_dir: Path, artifact_path: str, artifact_sha256: str, batch_path: str, tolerance: float) -> dict:
    pipeline = load_pipeline(run_dir / artifact_path, artifact_sha256)
    batch = pd.read_parquet(run_dir / batch_path)
    texts = list(batch["text"])
    proba = pipeline.predict_proba(texts)[:, 1]
    pred = np.asarray(pipeline.predict(texts), dtype=int)
    recorded_pred = batch["pred"].to_numpy(dtype=int)
    diff = float(np.max(np.abs(proba - batch["p_granted"].to_numpy(dtype=float)))) if len(batch) else 0.0
    return {"rows": int(len(batch)), "labels_identical": bool(np.array_equal(pred, recorded_pred)),
            "max_abs_probability_diff": diff, "probabilities_within_tolerance": bool(diff <= tolerance),
            "match": bool(np.array_equal(pred, recorded_pred) and diff <= tolerance), "_case_ids": list(batch["case_id"]),
            "_pred": pred, "_p": proba}


def _bundle_integrity(run_dir: Path, registry_path) -> dict:
    bundle_path = run_dir / "bundle_manifest.json"
    if not bundle_path.is_file():
        return {"ok": False, "error": "bundle_manifest.json is missing"}
    result = verify_manifest(run_dir, read_json(bundle_path)["files"])
    anchor = {"checked": False, "note": "no registry given: the manifest is checked against the files beside it only, which catches "
                                        "corruption and accidental edits but not a coordinated rewrite of the directory"}
    if registry_path is not None:
        runs = [r for r in Registry(registry_path).load()["runs"] if r["run_id"] == read_json(run_dir / "run_manifest.json")["run_id"]]
        recorded = runs[0]["bundle_manifest_sha256"] if runs else None
        matches = recorded == sha256_file(bundle_path)
        anchor = {"checked": True, "registered": bool(runs), "matches_registry_copy": bool(matches)}
        result["ok"] = bool(result["ok"] and matches)
    result["registry_anchor"] = anchor
    return result


def verify_run(run_dir, *, check_bundle: bool = True, tolerance: float = PROBABILITY_TOLERANCE, registry_path=None) -> dict:
    """Reload every saved pipeline (checksum first) and reproduce its recorded batch output; keep the two kinds of check apart:
    (1) each evaluated fold pipeline against the held-out predictions it produced during evaluation (also compared with the saved
    out-of-fold file), (2) the final refit against its own in-sample engineering batch. Returns a record; never raises for a failed item.

    With `check_bundle` (the default) the bundle manifest is verified FIRST and, if it does not verify, no pipeline is unpickled at all:
    a pickle can run code, so a bundle that fails its own manifest (or the registry copy of the manifest hash, when `registry_path` is
    given) is not opened. `check_bundle=False` is for the run that has just written the files and has no manifest yet."""
    run_dir = Path(run_dir)
    manifest = read_json(run_dir / "run_manifest.json")
    oof = pd.read_parquet(run_dir / "predictions_oof.parquet")
    folds_manifest = pd.read_csv(run_dir / "fold_manifest.csv")
    out = {"run_id": manifest["run_id"], "probability_tolerance": tolerance}
    refuse = None
    if check_bundle:
        out["bundle_integrity"] = _bundle_integrity(run_dir, registry_path)
        if not out["bundle_integrity"]["ok"]:
            refuse = "not loaded: the bundle does not verify against its manifest, so no model file was unpickled"
    folds_out = []
    for model_id, entries in manifest["artifacts"]["fold_pipelines"].items():
        for e in entries:
            item = {"model": model_id, "fold": e["fold"], "kind": "evaluated_fold_pipeline"}
            try:
                if refuse:
                    raise ArtifactError(refuse)
                r = _replay(run_dir, e["path"], e["sha256"], e["eval_batch"], tolerance)
                expected_ids = set(folds_manifest.loc[folds_manifest["fold"] == e["fold"], "case_id"])
                r["batch_is_exactly_the_folds_heldout_cases"] = bool(set(r["_case_ids"]) == expected_ids and len(r["_case_ids"]) == len(expected_ids))
                r["match"] = bool(r["match"] and r["batch_is_exactly_the_folds_heldout_cases"])
                saved = oof[(oof["model_id"] == model_id) & (oof["fold"] == e["fold"])].set_index("case_id").reindex(r["_case_ids"])
                same_as_oof = bool(saved["pred"].notna().all() and np.array_equal(saved["pred"].to_numpy(dtype=int), r["_pred"])
                                   and np.max(np.abs(saved["p_granted"].to_numpy(dtype=float) - r["_p"])) <= tolerance)
                item.update({k: v for k, v in r.items() if not k.startswith("_")})
                item["matches_saved_oof_predictions"] = same_as_oof
                item["match"] = bool(r["match"] and same_as_oof)
            except Exception as err:     # any failure to unpickle or replay (another library version, a damaged file) is a recorded failure
                item.update({"match": False, "error": f"{type(err).__name__}: {err}"})
            folds_out.append(item)
    out["fold_pipeline_reload"] = {"contract": "reload reproduces the saved held-out predictions: labels identical, probabilities within tolerance",
                                   "checked": len(folds_out), "all_match": bool(folds_out and all(i["match"] for i in folds_out)),
                                   "items": folds_out}
    final = manifest["artifacts"]["final_pipeline"]
    final_out = {"model": final["model"], "kind": "final_refit", "note": ENGINEERING_NOTE}
    try:
        if refuse:
            raise ArtifactError(refuse)
        r = _replay(run_dir, final["path"], final["sha256"], final["replay_batch"], tolerance)
        final_out.update({k: v for k, v in r.items() if not k.startswith("_")})
    except Exception as err:
        final_out.update({"match": False, "error": f"{type(err).__name__}: {err}"})
    out["final_pipeline_replay"] = {"contract": "reload reproduces the final pipeline's own recorded batch output (in-sample)", **final_out}
    out["all_checks_passed"] = bool(out["fold_pipeline_reload"]["all_match"] and out["final_pipeline_replay"]["match"]
                                    and out.get("bundle_integrity", {"ok": True})["ok"])
    return out
