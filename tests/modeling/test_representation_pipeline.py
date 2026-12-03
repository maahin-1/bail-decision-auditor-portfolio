import dataclasses
import json

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

from bail_auditor.modeling.representation_pipeline import STALE_OUTPUTS, run_representations  # noqa: E402
from bail_auditor.modeling.representations import RepresentationConfig  # noqa: E402

CFG = RepresentationConfig(
    max_length=16, batch_size=8, svd_components=4, k_neighbours=3, min_section_lift=0.0
)


@pytest.fixture
def unified(make_separable):
    texts, labels = make_separable(30)
    rows = []
    for i, (text, label) in enumerate(zip(texts, labels)):
        rows.append(
            (f"cid-{i:04d}", "bail1200" if i % 2 else "ildc", text,
             "302 IPC;34 IPC" if label else "420",
             "bail_granted" if label else "bail_denied")
        )
    return pd.DataFrame(
        rows, columns=["case_id", "source_dataset", "fact_summary", "offense_sections", "outcome"]
    )


def _run(df, cfg, tmp_path, make_tiny_encoder, tiny_tokenizer, name="out"):
    return run_representations(df, cfg, tiny_tokenizer, make_tiny_encoder, "cpu", tmp_path / name)


def test_writes_both_representations_index_and_report(unified, tmp_path, make_tiny_encoder, tiny_tokenizer):
    report = _run(unified, CFG, tmp_path, make_tiny_encoder, tiny_tokenizer)
    out = tmp_path / "out"
    base = np.load(out / "representations_base.npy")
    tfidf = np.load(out / "representations_tfidf_svd.npy")
    index = pd.read_csv(out / "representation_index.csv")
    assert base.shape == (len(unified), 32) and tfidf.shape[0] == len(unified)
    assert index["case_id"].tolist() == unified["case_id"].tolist()
    assert set(index.columns) == {"case_id", "source_dataset", "eligible_for_check"}
    assert index["eligible_for_check"].all()
    on_disk = json.loads((out / "representation_report.json").read_text(encoding="utf-8"))
    assert set(on_disk["lifts"]) == {"base", "tfidf_svd"}
    assert on_disk["selection"]["selected"] in {"base", "tfidf_svd", None}
    assert report["n_cases"] == len(unified)
    assert on_disk["environment"]["data_sha256"]


def test_is_outcome_blind(unified, tmp_path, make_tiny_encoder, tiny_tokenizer):
    import torch

    fresh_encoder = make_tiny_encoder

    def make_tiny_encoder():  # same weights in both runs, so only the data can differ
        torch.manual_seed(0)
        return fresh_encoder()
    first = _run(unified.drop(columns=["outcome"]), CFG, tmp_path, make_tiny_encoder, tiny_tokenizer, "a")
    shuffled = unified.copy()
    shuffled["outcome"] = shuffled["outcome"].sample(frac=1, random_state=3).to_numpy()
    second = _run(shuffled, CFG, tmp_path, make_tiny_encoder, tiny_tokenizer, "b")
    for name in ("representations_tfidf_svd.npy", "representations_base.npy"):
        np.testing.assert_allclose(np.load(tmp_path / "a" / name), np.load(tmp_path / "b" / name))
    assert first["lifts"]["tfidf_svd"] == second["lifts"]["tfidf_svd"]
    assert first["lifts"]["base"] == second["lifts"]["base"]
    assert first["selection"] == second["selection"]


def test_eligible_for_check_marks_rows_without_sections(unified, tmp_path, make_tiny_encoder, tiny_tokenizer):
    extra = pd.DataFrame(
        [
            ("cid-empty", "ildc", "accused custody release weak evidence theft caseE", "", "bail_granted"),
            ("cid-nan", "bail1200", "flight risk strong evidence fraud caseN", np.nan, "bail_denied"),
        ],
        columns=unified.columns,
    )
    df = pd.concat([unified, extra], ignore_index=True)
    report = _run(df, CFG, tmp_path, make_tiny_encoder, tiny_tokenizer)
    index = pd.read_csv(tmp_path / "out" / "representation_index.csv")
    ineligible = set(index.loc[~index["eligible_for_check"], "case_id"])
    assert ineligible == {"cid-empty", "cid-nan"}
    assert index["eligible_for_check"].sum() == len(unified)
    for name in ("base", "tfidf_svd"):
        assert report["lifts"][name]["eligible"] == len(unified)


def test_report_is_written_atomically(unified, tmp_path, monkeypatch, make_tiny_encoder, tiny_tokenizer):
    from bail_auditor.modeling import representation_pipeline as rp

    def boom(*args, **kwargs):
        raise RuntimeError("serialise boom")

    monkeypatch.setattr(rp.json, "dumps", boom)
    with pytest.raises(RuntimeError, match="serialise boom"):
        _run(unified, CFG, tmp_path, make_tiny_encoder, tiny_tokenizer)
    out = tmp_path / "out"
    assert not (out / "representation_report.json").exists()
    assert not [p for p in out.iterdir() if p.suffix == ".tmp" or "report" in p.name]


def test_crash_mid_write_leaves_no_truncated_report(unified, tmp_path, monkeypatch, make_tiny_encoder, tiny_tokenizer):
    from pathlib import Path

    real_write_text = Path.write_text

    def partial_write(self, data, *args, **kwargs):
        real_write_text(self, data[: len(data) // 2], *args, **kwargs)
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_text", partial_write)
    with pytest.raises(OSError, match="disk full"):
        _run(unified, CFG, tmp_path, make_tiny_encoder, tiny_tokenizer)
    out = tmp_path / "out"
    assert not (out / "representation_report.json").exists()
    assert not [p for p in out.iterdir() if "report" in p.name]


def test_unselected_when_no_representation_reaches_the_minimum(unified, tmp_path, make_tiny_encoder, tiny_tokenizer):
    cfg = dataclasses.replace(CFG, min_section_lift=99.0)
    report = _run(unified, cfg, tmp_path, make_tiny_encoder, tiny_tokenizer)
    assert report["selection"]["selected"] is None
    assert (tmp_path / "out" / "representations_base.npy").exists()


def test_stale_outputs_are_cleared_and_a_crash_leaves_no_report(unified, tmp_path, make_tiny_encoder, tiny_tokenizer):
    out = tmp_path / "out"
    out.mkdir()
    for name in STALE_OUTPUTS:
        (out / name).write_text("stale")

    def boom():
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        run_representations(unified, CFG, tiny_tokenizer, boom, "cpu", out)
    assert not (out / "representation_report.json").exists()
    assert not (out / "representations_base.npy").exists()


def test_requires_the_needed_columns(unified, tmp_path, make_tiny_encoder, tiny_tokenizer):
    with pytest.raises(ValueError, match="offense_sections"):
        _run(unified.drop(columns=["offense_sections"]), CFG, tmp_path, make_tiny_encoder, tiny_tokenizer)


def test_report_records_per_source_eligibility(unified, tmp_path, make_tiny_encoder, tiny_tokenizer):
    extra = pd.DataFrame(
        [
            ("cid-empty", "ildc", "accused custody release weak evidence theft caseE", "", "bail_granted"),
            ("cid-nan", "ildc", "flight risk strong evidence fraud caseN", np.nan, "bail_denied"),
            ("cid-nan2", "bail1200", "bail surety strong evidence caseM", np.nan, "bail_denied"),
        ],
        columns=unified.columns,
    )
    df = pd.concat([unified, extra], ignore_index=True)
    report = _run(df, CFG, tmp_path, make_tiny_encoder, tiny_tokenizer)
    by_source = report["eligible_by_source"]
    n_ildc = int((df["source_dataset"] == "ildc").sum())
    n_bail = int((df["source_dataset"] == "bail1200").sum())
    assert by_source == {
        "ildc": {"n": n_ildc, "eligible": n_ildc - 2},
        "bail1200": {"n": n_bail, "eligible": n_bail - 1},
    }
    assert all(type(v) is int for d in by_source.values() for v in d.values())
    assert sum(d["n"] for d in by_source.values()) == report["n_cases"]
    assert sum(d["eligible"] for d in by_source.values()) == report["lifts"]["base"]["eligible"]


def test_report_hashes_tie_vectors_to_report(unified, tmp_path, make_tiny_encoder, tiny_tokenizer):
    import hashlib

    report = _run(unified, CFG, tmp_path, make_tiny_encoder, tiny_tokenizer)
    out = tmp_path / "out"
    names = ["representations_base.npy", "representations_tfidf_svd.npy", "representation_index.csv"]
    assert set(report["artifacts_sha256"]) == set(names)
    on_disk = json.loads((out / "representation_report.json").read_text(encoding="utf-8"))
    for name in names:
        digest = hashlib.sha256((out / name).read_bytes()).hexdigest()
        assert report["artifacts_sha256"][name] == digest == on_disk["artifacts_sha256"][name]
    arr = np.load(out / "representations_base.npy")
    arr[0, 0] += 1.0
    np.save(out / "representations_base.npy", arr)
    changed = hashlib.sha256((out / "representations_base.npy").read_bytes()).hexdigest()
    assert changed != report["artifacts_sha256"]["representations_base.npy"]


@pytest.mark.filterwarnings("ignore:.*divide:RuntimeWarning")
def test_report_is_strict_json_when_lifts_are_nan(unified, tmp_path, make_tiny_encoder, tiny_tokenizer):
    df = unified.copy()
    df["fact_summary"] = df["fact_summary"].iloc[0]  # one identical-text group, so lifts are NaN
    report = _run(df, CFG, tmp_path, make_tiny_encoder, tiny_tokenizer)

    def reject(token):
        raise ValueError(f"non-strict JSON token {token}")

    text = (tmp_path / "out" / "representation_report.json").read_text(encoding="utf-8")
    loaded = json.loads(text, parse_constant=reject)
    assert loaded["lifts"]["base"]["lift"] is None
    assert loaded["selection"]["selected"] is None
    assert report["selection"]["selected"] is None
