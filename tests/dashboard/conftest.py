import hashlib
import shutil

import numpy as np
import pytest

from bail_auditor.audit.config import AuditConfig
from bail_auditor.audit.pipeline import run_audit
from bail_auditor.audit.posthoc import run_era_analysis, write_era_outputs
from bail_auditor.audit.quality import run_quality_checks, write_quality_outputs
from bail_auditor.decision.experiment import DecisionConfig, run_experiment
from bail_auditor.ibps.audit import IbpsConfig, run_ibps_audit
from frames import build_audit_frame, build_decision_frame, build_ibps_raw

CFG = AuditConfig(n_perm=499, power_trials=4, power_n_perm=49)
IBPS_CFG = IbpsConfig(n_perm=499, power_trials=4, power_n_perm=99, power_drops=(0.3,))


@pytest.fixture(scope="session")
def _inputs_master(tmp_path_factory):
    """One small real run of every input the dashboard bundle reads."""
    root = tmp_path_factory.mktemp("dash_master")
    df = build_audit_frame(n_per_region=90, drop_region="C", drop=0.4, seed=3)
    df["fact_summary"] = "SECRETFACT text that must never reach the bundle"
    rng = np.random.default_rng(5)
    recorded = rng.random(len(df)) < 0.5
    df["custody_duration_available"] = recorded
    df["custody_duration_days"] = np.where(recorded, rng.integers(20, 900, len(df)), np.nan)
    csv = root / "unified_cases.csv"
    df.to_csv(csv, index=False)
    sha = hashlib.sha256(csv.read_bytes()).hexdigest()
    phase3 = root / "phase3"
    run_audit(df, CFG, phase3, data_sha256=sha)
    write_era_outputs(run_era_analysis(df, CFG), phase3)
    write_quality_outputs(run_quality_checks(df, CFG), phase3)
    ibps = root / "ibps"
    run_ibps_audit(build_ibps_raw(drop_court="Bombay", drop=0.35, seed=3), IBPS_CFG, ibps)
    decision = root / "decision"
    run_experiment(build_decision_frame(n_train=200, n_val=60, n_test=100), {}, DecisionConfig(n_boot=100),
                   decision, {"smoke": False})
    return {"root": root, "csv": csv, "phase3": phase3, "ibps": ibps, "decision": decision / "decision_experiment.json"}


@pytest.fixture
def inputs(_inputs_master, tmp_path):
    """A private copy per test, so a test may tamper with its files."""
    target = tmp_path / "inputs"
    shutil.copytree(_inputs_master["root"], target)
    return {"csv": target / "unified_cases.csv", "phase3": target / "phase3", "ibps": target / "ibps",
            "decision": target / "decision" / "decision_experiment.json"}
