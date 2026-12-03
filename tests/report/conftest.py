import shutil

import pandas as pd
import pytest

from bail_auditor.audit.config import AuditConfig
from bail_auditor.audit.pipeline import run_audit
from bail_auditor.audit.posthoc import run_era_analysis, write_era_outputs
from bail_auditor.audit.quality import run_quality_checks, write_quality_outputs
from bail_auditor.ibps.audit import IbpsConfig, run_ibps_audit
from frames import build_audit_frame, build_ibps_raw

CFG = AuditConfig(n_perm=499, power_trials=4, power_n_perm=49)


@pytest.fixture(scope="session")
def _phase3_master(tmp_path_factory):
    """One real (small) Phase 3 run: region C has a planted effect, so it becomes a headline finding."""
    out = tmp_path_factory.mktemp("phase3_master")
    df = build_audit_frame(n_per_region=90, drop_region="C", drop=0.4, seed=3)
    extra = df.head(4).copy()
    extra["case_id"] = [f"x{i}" for i in range(4)]
    extra["bail_type"] = ["Interim", "Interim", "Regular", "Regular"]
    extra["bail_cancellation_case"] = [False, False, True, True]
    unified = pd.concat([df, extra], ignore_index=True)
    run_audit(unified, CFG, out)
    write_era_outputs(run_era_analysis(unified, CFG), out)
    write_quality_outputs(run_quality_checks(unified, CFG), out)
    return out


@pytest.fixture
def phase3_dir(_phase3_master, tmp_path):
    """A private copy per test, so a test may tamper with its files."""
    target = tmp_path / "phase3"
    shutil.copytree(_phase3_master, target)
    return target


IBPS_CFG = IbpsConfig(n_perm=499, power_trials=4, power_n_perm=99, power_drops=(0.3,))


@pytest.fixture(scope="session")
def _ibps_master(tmp_path_factory):
    """A small real run of the external check: Bombay planted lower, label audit below the bar (the default)."""
    out = tmp_path_factory.mktemp("ibps_master")
    run_ibps_audit(build_ibps_raw(drop_court="Bombay", drop=0.35, seed=3), IBPS_CFG, out)
    return out


@pytest.fixture
def ibps_dir(_ibps_master, tmp_path):
    target = tmp_path / "ibps"
    shutil.copytree(_ibps_master, target)
    return target
