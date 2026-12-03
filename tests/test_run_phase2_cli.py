import dataclasses
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from run_phase2 import check_smoke_overwrite, resolve_model_revision, resolve_out_dir  # noqa: E402


@pytest.mark.parametrize(
    "out,smoke,expected",
    [
        (None, False, "artifacts/phase2"),
        (None, True, "artifacts/phase2_smoke"),
        ("x/y", False, "x/y"),
        ("x/y", True, "x/y"),
    ],
)
def test_resolve_out_dir(out, smoke, expected):
    assert resolve_out_dir(out, smoke) == expected


def _metrics(d, smoke):
    d.mkdir(parents=True, exist_ok=True)
    (d / "metrics.json").write_text(json.dumps({"smoke": smoke}), encoding="utf-8")


def test_smoke_refuses_real_run_dir(tmp_path):
    _metrics(tmp_path, False)
    with pytest.raises(SystemExit, match="smoke"):
        check_smoke_overwrite(str(tmp_path), True)


def test_smoke_allowed_over_smoke_dir(tmp_path):
    _metrics(tmp_path, True)
    check_smoke_overwrite(str(tmp_path), True)


def test_smoke_allowed_in_empty_or_missing_dir(tmp_path):
    check_smoke_overwrite(str(tmp_path), True)
    check_smoke_overwrite(str(tmp_path / "missing"), True)


def test_smoke_allowed_with_malformed_metrics(tmp_path):
    (tmp_path / "metrics.json").write_text("{not json", encoding="utf-8")
    check_smoke_overwrite(str(tmp_path), True)


def test_non_smoke_never_raises(tmp_path):
    _metrics(tmp_path, False)
    check_smoke_overwrite(str(tmp_path), False)
    _metrics(tmp_path, True)
    check_smoke_overwrite(str(tmp_path), False)


def _index(d, smoke_values):
    d.mkdir(parents=True, exist_ok=True)
    lines = ["case_id,smoke"] + [f"c{i},{v}" for i, v in enumerate(smoke_values)]
    (d / "embedding_index.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_smoke_refuses_real_embedding_index_even_without_metrics(tmp_path):
    _index(tmp_path, [False, False])
    with pytest.raises(SystemExit, match="smoke"):
        check_smoke_overwrite(str(tmp_path), True)


def test_smoke_refuses_real_index_with_malformed_metrics(tmp_path):
    (tmp_path / "metrics.json").write_text("{not json", encoding="utf-8")
    _index(tmp_path, [False])
    with pytest.raises(SystemExit, match="smoke"):
        check_smoke_overwrite(str(tmp_path), True)


def test_smoke_allowed_over_smoke_index(tmp_path):
    _index(tmp_path, [True, True])
    check_smoke_overwrite(str(tmp_path), True)


def test_smoke_allowed_with_unreadable_or_columnless_index(tmp_path):
    (tmp_path / "embedding_index.csv").write_bytes(b"\xff\xfe\x00garbage\x00")
    check_smoke_overwrite(str(tmp_path), True)
    (tmp_path / "embedding_index.csv").write_text("case_id\nc1\n", encoding="utf-8")
    check_smoke_overwrite(str(tmp_path), True)
    (tmp_path / "embedding_index.csv").write_text("", encoding="utf-8")
    check_smoke_overwrite(str(tmp_path), True)


def test_resolve_model_revision_returns_pin_without_lookup():
    def lookup(name):
        raise AssertionError("lookup must not be called")

    assert resolve_model_revision("m", "deadbeef", lookup) == "deadbeef"


def test_resolve_model_revision_uses_lookup_once():
    calls = []

    def lookup(name):
        calls.append(name)
        return "sha-from-hub"

    assert resolve_model_revision("some/model", None, lookup) == "sha-from-hub"
    assert calls == ["some/model"]


def test_config_model_revision_defaults_to_none():
    from bail_auditor.modeling.config import Phase2Config

    assert Phase2Config().model_revision is None
    assert dataclasses.replace(Phase2Config(), model_revision="x").model_revision == "x"


def _run_main(monkeypatch, tmp_path, *argv):
    import types

    import pandas as pd

    import run_phase2 as script
    seen = {}
    monkeypatch.setattr(script.pd, "read_csv", lambda path, *a, **k: seen.setdefault("csv", str(path)) and pd.DataFrame({"source_dataset": ["a"], "case_id": ["x"]}))
    monkeypatch.setattr(script, "resolve_model_revision", lambda name, rev: "rev")
    monkeypatch.setattr(script, "AutoTokenizer", types.SimpleNamespace(from_pretrained=lambda *a, **k: None))

    def fake(df, cfg, tok, mk_c, mk_e, device, out_dir, *, mode, smoke):
        seen["mode"] = mode
        return {"smoke": smoke, "summary": {}, "gate": {"passed": True}}
    monkeypatch.setattr(script, "run_phase2", fake)
    monkeypatch.setattr(sys, "argv", ["run_phase2.py", "--out", str(tmp_path / "o"), *argv])
    assert script.main() == 0
    return seen


def test_the_default_mode_is_validated_and_reads_the_target_status_table(monkeypatch, tmp_path):
    seen = _run_main(monkeypatch, tmp_path)
    assert seen["mode"] == "validated" and seen["csv"].endswith("unified_cases.targets_v2.csv")


def test_historical_reproduction_needs_the_explicit_flag_and_reads_the_original_table(monkeypatch, tmp_path):
    seen = _run_main(monkeypatch, tmp_path, "--mode", "historical")
    assert seen["mode"] == "historical" and seen["csv"].endswith("unified_cases.csv")
