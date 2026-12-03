import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from make_colab_bundle import build_bundle  # noqa: E402


def _project(root):
    (root / "src" / "pkg" / "__pycache__").mkdir(parents=True)
    (root / "src" / "pkg" / "mod.py").write_text("x = 1")
    (root / "src" / "pkg" / "__pycache__" / "mod.cpython-313.pyc").write_bytes(b"x")
    (root / "tests").mkdir()
    (root / "tests" / "test_a.py").write_text("")
    (root / "scripts").mkdir()
    (root / "scripts" / "run_phase2.py").write_text("")
    (root / "scripts" / "run_representations.py").write_text("")
    (root / "scripts" / "run_decision_experiment.py").write_text("")
    for name in ("pytest.ini", "requirements.txt", "requirements-modeling.txt"):
        (root / name).write_text("")
    (root / "data" / "processed").mkdir(parents=True)
    (root / "data" / "processed" / "unified_cases.csv").write_text("secret")
    (root / "docs").mkdir()
    (root / "docs" / "plan.md").write_text("private")
    (root / "PRD-1.md").write_text("private")


def test_bundle_contains_code_and_excludes_data_docs_and_caches(tmp_path):
    root = tmp_path / "proj"
    _project(root)
    dest = tmp_path / "out" / "bundle.zip"
    names = build_bundle(root, dest)
    with zipfile.ZipFile(dest) as zf:
        assert sorted(zf.namelist()) == sorted(names)
    assert "src/pkg/mod.py" in names and "scripts/run_phase2.py" in names
    assert "scripts/run_representations.py" in names and "scripts/run_decision_experiment.py" in names
    assert not any("__pycache__" in n or n.endswith(".pyc") for n in names)
    assert not any(n.startswith(("data/", "docs/")) or "PRD" in n or "TRD" in n for n in names)


def test_bundle_raises_when_an_expected_entry_is_missing(tmp_path):
    root = tmp_path / "proj"
    _project(root)
    (root / "pytest.ini").unlink()
    with pytest.raises(FileNotFoundError):
        build_bundle(root, tmp_path / "bundle.zip")
