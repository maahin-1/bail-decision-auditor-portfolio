import dataclasses
import gc
import hashlib
import json
import weakref

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

from bail_auditor.modeling.config import Phase2Config  # noqa: E402
from bail_auditor.modeling.pipeline import STALE_OUTPUTS, run_phase2  # noqa: E402

CFG = Phase2Config(
    max_length=16, batch_size=8, learning_rate=5e-3, warmup_fraction=0.0,
    max_epochs=8, patience=8, seeds=(1, 2), bootstrap_samples=50,
    min_macro_f1=0.5, min_margin_over_majority=0.0, max_shortfall_vs_tfidf=1.0,
)


@pytest.fixture
def unified(make_separable):
    rows = []
    for source in ("bail1200", "ildc"):
        texts, labels = make_separable(30, offset=0 if source == "bail1200" else 500)
        for i, (text, label) in enumerate(zip(texts, labels)):
            rows.append(
                (f"cid-{source}-{i:04d}", source, text,
                 "bail_granted" if label else "bail_denied")
            )
    return pd.DataFrame(rows, columns=["case_id", "source_dataset", "fact_summary", "outcome"])


def _run(unified, cfg, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer):
    return run_phase2(
        unified, cfg, tiny_tokenizer, make_tiny_classifier, make_tiny_encoder,
        "cpu", tmp_path / "out", mode="historical")


def test_passing_gate_writes_metrics_and_embeddings(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    result = _run(unified, CFG, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    out = tmp_path / "out"
    assert result["gate"]["passed"] is True
    assert len(result["runs"]) == 2
    assert list(result["config"]["seeds"]) == list(CFG.seeds)
    assert set(result["runs"][0]["test"]["by_source"]) == {"bail1200", "ildc"}
    base = np.load(out / "embeddings_base.npy")
    tuned = np.load(out / "embeddings_finetuned.npy")
    index = pd.read_csv(out / "embedding_index.csv")
    assert base.shape == tuned.shape == (len(unified), 32)
    assert index["case_id"].tolist() == unified["case_id"].tolist()
    assert set(index["split"]) == {"train", "val", "test"}
    assert (out / "splits.csv").exists() and (out / "metrics.json").exists()
    # the majority baseline is a constant class chosen from the TRAIN split and scored on the TEST split
    splits = pd.read_csv(out / "splits.csv").merge(unified[["case_id", "outcome"]], on="case_id")
    labels = (splits["outcome"] == "bail_granted").astype(int)
    train_labels, test_labels = labels[splits["split"] == "train"], labels[splits["split"] == "test"]
    base = result["baselines"]
    assert base["majority_class_from_train"] == (1 if train_labels.sum() * 2 > len(train_labels) else 0)
    assert base["majority_accuracy"] == pytest.approx(float((test_labels == base["majority_class_from_train"]).mean()))
    assert "training labels" in base["majority_accuracy_definition"]
    assert base["majority_accuracy_historical_definition_for_comparison"] == pytest.approx(max(test_labels.mean(), 1 - test_labels.mean()))


def test_failing_gate_writes_metrics_but_no_embeddings(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    cfg = dataclasses.replace(CFG, min_macro_f1=1.01)
    result = _run(unified, cfg, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    out = tmp_path / "out"
    assert result["gate"]["passed"] is False
    assert result["gate"]["reasons"]
    assert (out / "metrics.json").exists()
    assert not (out / "embeddings_base.npy").exists()
    assert not (out / "embeddings_finetuned.npy").exists()


def test_metrics_file_is_aggregate_only(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    _run(unified, CFG, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    text = (tmp_path / "out" / "metrics.json").read_text(encoding="utf-8")
    assert not any(case_id in text for case_id in unified["case_id"])
    assert "prediction" not in json.loads(text)


def test_run_is_deterministic(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    outs = []
    results = []
    for name in ("a", "b"):
        out = tmp_path / name
        results.append(
            run_phase2(
                unified, CFG, tiny_tokenizer, make_tiny_classifier, make_tiny_encoder,
                "cpu", out, mode="historical")
        )
        outs.append(out)
    for ra, rb in zip(results[0]["runs"], results[1]["runs"]):
        assert ra["test"]["pooled"]["macro_f1"] == rb["test"]["pooled"]["macro_f1"]
    assert results[0]["summary"] == results[1]["summary"]
    a = np.load(outs[0] / "embeddings_finetuned.npy")
    b = np.load(outs[1] / "embeddings_finetuned.npy")
    assert np.allclose(a, b)


def _plant_stale(out):
    out.mkdir(parents=True, exist_ok=True)
    for name in STALE_OUTPUTS:
        (out / name).write_text("stale", encoding="utf-8")


def test_failing_gate_removes_stale_embeddings(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    out = tmp_path / "out"
    _plant_stale(out)
    cfg = dataclasses.replace(CFG, min_macro_f1=1.01)
    result = _run(unified, cfg, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    assert result["gate"]["passed"] is False
    assert (out / "metrics.json").exists()
    assert (out / "metrics.json").read_text(encoding="utf-8") != "stale"
    assert (out / "splits.csv").read_text(encoding="utf-8") != "stale"
    for name in STALE_OUTPUTS:
        if name not in ("metrics.json", "splits.csv"):
            assert not (out / name).exists()


def test_passing_gate_replaces_stale_embeddings(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    out = tmp_path / "out"
    _plant_stale(out)
    result = _run(unified, CFG, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    assert result["gate"]["passed"] is True
    assert np.load(out / "embeddings_base.npy").shape == (len(unified), 32)
    assert np.load(out / "embeddings_finetuned.npy").shape == (len(unified), 32)
    assert len(pd.read_csv(out / "embedding_index.csv")) == len(unified)


def test_smoke_flag_is_recorded(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    default = _run(unified, CFG, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    assert default["smoke"] is False
    assert json.loads((tmp_path / "out" / "metrics.json").read_text(encoding="utf-8"))["smoke"] is False
    smoke = run_phase2(
        unified, CFG, tiny_tokenizer, make_tiny_classifier, make_tiny_encoder,
        "cpu", tmp_path / "smoke_out", smoke=True, mode="historical")
    assert smoke["smoke"] is True
    written = json.loads((tmp_path / "smoke_out" / "metrics.json").read_text(encoding="utf-8"))
    assert written["smoke"] is True


def test_crashed_run_leaves_no_stale_verdict(
    unified, tmp_path, make_tiny_encoder, tiny_tokenizer
):
    out = tmp_path / "out"
    out.mkdir()
    (out / "metrics.json").write_text(json.dumps({"gate": {"passed": True}}), encoding="utf-8")
    (out / "splits.csv").write_text("stale", encoding="utf-8")
    _plant_stale(out)

    def boom():
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        run_phase2(unified, CFG, tiny_tokenizer, boom, make_tiny_encoder, "cpu", out, mode="historical")
    assert not (out / "metrics.json").exists()
    # splits.csv is rewritten by the new run before the crash; the stale content must be gone.
    assert (out / "splits.csv").read_text(encoding="utf-8") != "stale"
    for name in STALE_OUTPUTS:
        if name != "splits.csv":
            assert not (out / name).exists()


def test_at_most_one_model_resident_when_building_next(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    refs = []
    live_at_build = []

    def factory():
        gc.collect()
        live_at_build.append(sum(r() is not None for r in refs))
        model = make_tiny_classifier()
        refs.append(weakref.ref(model))
        return model

    cfg = dataclasses.replace(CFG, seeds=(1, 2, 3))
    run_phase2(unified, cfg, tiny_tokenizer, factory, make_tiny_encoder, "cpu", tmp_path / "out", mode="historical")
    assert len(live_at_build) == 3
    assert max(live_at_build) <= 1


def test_environment_metadata(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    result = _run(unified, CFG, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    env = result["environment"]
    for key in ("python", "torch", "transformers", "scikit_learn", "pandas", "numpy",
                "cuda_device", "model_revision", "data_sha256"):
        assert key in env
    assert len(env["data_sha256"]) == 64
    int(env["data_sha256"], 16)
    written = json.loads((tmp_path / "out" / "metrics.json").read_text(encoding="utf-8"))
    assert written["environment"]["data_sha256"] == env["data_sha256"]


def test_data_sha256_tracks_input_frame(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    r1 = run_phase2(unified, CFG, tiny_tokenizer, make_tiny_classifier, make_tiny_encoder,
                    "cpu", tmp_path / "a", mode="historical")
    r2 = run_phase2(unified, CFG, tiny_tokenizer, make_tiny_classifier, make_tiny_encoder,
                    "cpu", tmp_path / "b", mode="historical")
    flipped = unified.copy()
    flipped.loc[0, "outcome"] = (
        "bail_denied" if flipped.loc[0, "outcome"] == "bail_granted" else "bail_granted"
    )
    r3 = run_phase2(flipped, CFG, tiny_tokenizer, make_tiny_classifier, make_tiny_encoder,
                    "cpu", tmp_path / "c", mode="historical")
    assert r1["environment"]["data_sha256"] == r2["environment"]["data_sha256"]
    assert r1["environment"]["data_sha256"] != r3["environment"]["data_sha256"]


def test_summary_best_seed_f1_and_sample_sd(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    result = _run(unified, CFG, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    f1_by_seed = {r["seed"]: r["test"]["pooled"]["macro_f1"] for r in result["runs"]}
    s = result["summary"]
    assert s["best_seed_test_macro_f1"] == f1_by_seed[s["best_seed_by_val"]]
    assert s["macro_f1_sd"] == pytest.approx(float(np.std(list(f1_by_seed.values()), ddof=1)))


def test_single_seed_sd_is_zero(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    cfg = dataclasses.replace(CFG, seeds=(1,))
    result = _run(unified, cfg, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    assert result["summary"]["macro_f1_sd"] == 0.0


@pytest.mark.parametrize("smoke", [False, True])
def test_embedding_index_has_smoke_column(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer, smoke
):
    run_phase2(unified, CFG, tiny_tokenizer, make_tiny_classifier, make_tiny_encoder,
               "cpu", tmp_path / "out", smoke=smoke, mode="historical")
    index = pd.read_csv(tmp_path / "out" / "embedding_index.csv")
    assert index["smoke"].dtype == bool
    assert (index["smoke"] == smoke).all()


def _metrics_json(tmp_path):
    return json.loads((tmp_path / "out" / "metrics.json").read_text(encoding="utf-8"))


def test_model_revision_pinned_in_config_is_recorded(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    cfg = dataclasses.replace(CFG, model_revision="abc123")
    result = _run(unified, cfg, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    assert result["environment"]["model_revision"] == "abc123"
    assert _metrics_json(tmp_path)["environment"]["model_revision"] == "abc123"


def test_model_revision_falls_back_when_unpinned(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    result = _run(unified, CFG, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    assert result["environment"]["model_revision"] is None


def test_data_sha256_is_platform_independent(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    result = _run(unified, CFG, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    expected = hashlib.sha256(
        unified.to_csv(index=False, lineterminator="\n").encode("utf-8")
    ).hexdigest()
    assert result["environment"]["data_sha256"] == expected


def test_embeddings_written_flag_true_on_pass(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    result = _run(unified, CFG, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    assert result["embeddings_written"] is True
    assert _metrics_json(tmp_path)["embeddings_written"] is True


def test_embeddings_written_flag_false_on_failed_gate(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer
):
    cfg = dataclasses.replace(CFG, min_macro_f1=1.01)
    result = _run(unified, cfg, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    assert result["embeddings_written"] is False
    assert _metrics_json(tmp_path)["embeddings_written"] is False


def test_crash_during_extraction_leaves_embeddings_written_false(
    unified, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer, monkeypatch
):
    import bail_auditor.modeling.pipeline as pipeline

    real = pipeline.extract_embeddings
    calls = []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("oom")
        return real(*args, **kwargs)

    monkeypatch.setattr(pipeline, "extract_embeddings", flaky)
    with pytest.raises(RuntimeError, match="oom"):
        _run(unified, CFG, tmp_path, make_tiny_classifier, make_tiny_encoder, tiny_tokenizer)
    written = _metrics_json(tmp_path)
    assert written["gate"]["passed"] is True
    assert written["embeddings_written"] is False
