import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from run_audit import DEFAULT_OUT, main, resolve_out_dir  # noqa: E402


def test_resolve_out_dir_defaults_and_refuses_overrides_into_the_real_dir(tmp_path):
    assert resolve_out_dir(None, overridden=False) == DEFAULT_OUT
    assert Path(DEFAULT_OUT).is_absolute()
    assert resolve_out_dir(str(tmp_path), overridden=True) == str(tmp_path)
    with pytest.raises(SystemExit):
        resolve_out_dir(None, overridden=True)
    with pytest.raises(SystemExit):
        resolve_out_dir(DEFAULT_OUT, overridden=True)  # the real directory, given explicitly


def test_cli_runs_end_to_end_on_a_csv(make_audit_frame, tmp_path, capsys):
    csv = tmp_path / "unified.csv"
    make_audit_frame(n_per_region=60, seed=2).to_csv(csv, index=False)
    out = tmp_path / "out"
    code = main(["--csv", str(csv), "--out", str(out), "--n-perm", "199", "--power-trials", "4"])
    assert code == 0
    report = json.loads((out / "consistency_report.json").read_text(encoding="utf-8"))
    assert report["config_overridden"] is True and report["config"]["n_perm"] == 199
    import hashlib
    assert report["data_sha256"] == hashlib.sha256(csv.read_bytes()).hexdigest()
    assert "robust" in json.loads(capsys.readouterr().out)
