import sys
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from run_representations import resolve_out_dir  # noqa: E402


def test_default_output_directory_is_phase2b():
    assert resolve_out_dir(None) == "artifacts/phase2b"
    assert resolve_out_dir("somewhere/else") == "somewhere/else"


import pandas as pd  # noqa: E402
import pytest  # noqa: E402

import run_representations as script  # noqa: E402


@pytest.fixture
def stubbed(monkeypatch, tmp_path):
    calls = {"tokenizer": [], "model": [], "cfg": None}
    csv = tmp_path / "cases.csv"
    pd.DataFrame({"case_id": ["a"], "fact_summary": ["x"]}).to_csv(csv, index=False)

    monkeypatch.setattr(
        script.AutoTokenizer, "from_pretrained",
        lambda *a, **k: calls["tokenizer"].append((a, k)) or "tok",
    )
    monkeypatch.setattr(
        script.AutoModel, "from_pretrained",
        lambda *a, **k: calls["model"].append((a, k)) or "model",
    )
    monkeypatch.setattr(script, "resolve_model_revision", lambda name, rev: "abc")

    def run(selected):
        def stub(unified, cfg, tokenizer, make_encoder, device, out_dir):
            calls["cfg"] = cfg
            make_encoder()
            return {"lifts": {}, "selection": {"selected": selected}}

        monkeypatch.setattr(script, "run_representations", stub)

    return calls, csv, run, monkeypatch, tmp_path


@pytest.mark.parametrize("selected,code", [("base", 0), (None, 2)])
def test_exit_code_follows_selection(stubbed, selected, code):
    calls, csv, run, monkeypatch, tmp_path = stubbed
    run(selected)
    monkeypatch.setattr(sys, "argv", ["run_representations.py", "--csv", str(csv), "--out", str(tmp_path / "o")])
    assert script.main() == code


def test_batch_size_and_pinned_revision_reach_the_loaders(stubbed):
    calls, csv, run, monkeypatch, tmp_path = stubbed
    run("base")
    monkeypatch.setattr(
        sys, "argv",
        ["run_representations.py", "--csv", str(csv), "--out", str(tmp_path / "o"), "--batch-size", "4"],
    )
    script.main()
    assert calls["cfg"].batch_size == 4
    assert calls["cfg"].model_revision == "abc"
    assert calls["tokenizer"][0][1]["revision"] == "abc"
    assert calls["model"][0][1]["revision"] == "abc"
    assert calls["model"][0][1]["use_safetensors"] is False
