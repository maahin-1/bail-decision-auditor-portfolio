import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from build_report import DEFAULT_ARTIFACTS, DEFAULT_OUT, main  # noqa: E402


def test_defaults_are_anchored_to_the_repo():
    assert Path(DEFAULT_ARTIFACTS).is_absolute() and Path(DEFAULT_OUT).is_absolute()
    assert Path(DEFAULT_OUT).parts[-2:] == ("reports", "phase4")


def test_cli_builds_and_prints_a_summary(phase3_dir, tmp_path, capsys):
    out = tmp_path / "site"
    assert main(["--artifacts", str(phase3_dir), "--out", str(out)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["pages"] == len(list(out.rglob("*.html"))) and len(summary["build_id"]) == 16


def test_cli_refuses_tampered_artifacts(phase3_dir, tmp_path, capsys):
    path = phase3_dir / "group_overview.csv"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert main(["--artifacts", str(phase3_dir), "--out", str(tmp_path / "site")]) == 2
    assert "REFUSED" in capsys.readouterr().err and not (tmp_path / "site").exists()


def test_cli_refuses_output_inside_artifacts(phase3_dir, capsys):
    assert main(["--artifacts", str(phase3_dir), "--out", str(phase3_dir / "site")]) == 2


@pytest.mark.skipif(not (ROOT / "artifacts" / "phase3" / "consistency_report.json").exists(),
                    reason="real Phase 3 artifacts not present")
def test_real_artifacts_build_with_zero_headline_findings(tmp_path):
    out = tmp_path / "site"
    assert main(["--artifacts", DEFAULT_ARTIFACTS, "--out", str(out)]) == 0
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "No region met the pre-registered standard for a headline finding" in index
    assert "0.674" in index and "Failed" in index
    assert (out / "regions" / "punjab.html").exists()
    assert len(list((out / "regions").glob("*.html"))) == 15 and len(list((out / "groups").glob("*.html"))) == 25


def test_cli_builds_the_external_page_when_given_the_artifacts_and_can_skip_it(phase3_dir, ibps_dir, tmp_path, capsys):
    with_page = tmp_path / "with"
    assert main(["--artifacts", str(phase3_dir), "--external", str(ibps_dir), "--out", str(with_page)]) == 0
    assert json.loads(capsys.readouterr().out)["external_page"] is True and (with_page / "external.html").exists()
    without = tmp_path / "without"
    assert main(["--artifacts", str(phase3_dir), "--external", str(ibps_dir), "--no-external",
                 "--out", str(without)]) == 0
    assert json.loads(capsys.readouterr().out)["external_page"] is False and not (without / "external.html").exists()


def test_cli_refuses_a_broken_external_directory(phase3_dir, ibps_dir, tmp_path, capsys):
    (ibps_dir / "exclusions.json").write_text("{}", encoding="utf-8")
    assert main(["--artifacts", str(phase3_dir), "--external", str(ibps_dir), "--out", str(tmp_path / "s")]) == 2
    assert "REFUSED" in capsys.readouterr().err
