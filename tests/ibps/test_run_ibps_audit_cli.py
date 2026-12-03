import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_ibps_audit  # noqa: E402
from bail_auditor.ibps.audit import IbpsConfig  # noqa: E402
from frames import build_ibps_raw as make_raw  # noqa: E402


def _write(raw, path):
    records = [{"CNR": r.CNR, "bail_type": r.bail_type, "outcome": r.outcome, "statutes": r.statutes,
                "past_criminal_record_exists": r.past_criminal_record_exists, "case_details": "x", "reasoning": "y"}
               for r in raw.itertuples(index=False)]
    path.write_text(json.dumps(records), encoding="utf-8")


def test_defaults_are_anchored_and_the_config_is_the_frozen_one():
    assert Path(run_ibps_audit.DEFAULT_IN).is_absolute() and Path(run_ibps_audit.DEFAULT_OUT).is_absolute()
    cfg = IbpsConfig()
    assert (cfg.n_perm, cfg.seed, cfg.q, cfg.min_gap_pp, cfg.power_drops) == (9999, 7, 0.05, 10.0, (0.05, 0.10, 0.20))


def test_cli_refuses_to_write_into_phase3_artifacts(tmp_path, capsys):
    src = tmp_path / "ibps.json"
    _write(make_raw(n_per_court=30), src)
    assert run_ibps_audit.main([str(src), str(ROOT / "artifacts" / "phase3")]) == 2
    assert "REFUSED" in capsys.readouterr().err
