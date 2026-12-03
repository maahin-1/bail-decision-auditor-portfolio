import json

import numpy as np
import pandas as pd
import pytest

from bail_auditor.audit.report import FORBIDDEN_PHRASES
from bail_auditor.ibps.audit import BELOW_FLOOR, IbpsConfig, label_gate, run_court_audit, run_ibps_audit
from bail_auditor.ibps.prepare import prepare
from frames import build_ibps_raw as make_raw

CFG = IbpsConfig(n_perm=499, power_trials=4, power_n_perm=99, power_drops=(0.3,))
def test_court_audit_flags_a_large_planted_gap_as_robust():
    df, _ = prepare(make_raw(drop_court="Bombay", drop=0.35, seed=3))
    table = run_court_audit(df, CFG)["regions"].set_index("region")
    assert table.loc["Bombay", "status"] == "robust" and table.loc["Bombay", "direction"] == "stricter"
    assert table.drop(index="Bombay")["status"].eq("not flagged").all()
    assert {"year_tested", "year_q", "year_flagged", "year_direction"} <= set(table.columns)


def test_a_significant_but_small_gap_is_below_the_minimum_gap():
    df, _ = prepare(make_raw(n_per_court=3000, drop_court="Kerala", drop=0.06, seed=4))
    cfg = IbpsConfig(n_perm=499, power_trials=1, power_n_perm=99, power_drops=(0.3,))
    table = run_court_audit(df, cfg)["regions"].set_index("region")
    assert table.loc["Kerala", "flagged"] and table.loc["Kerala", "status"] == BELOW_FLOOR
    assert abs(table.loc["Kerala", "diff_pp"]) < cfg.min_gap_pp


def test_label_gate_blocks_until_the_audit_is_recorded_and_passes():
    audit = {"n": 60, "min_correct": 54, "correct": None}
    assert label_gate(audit)["reliable"] is None
    assert label_gate({**audit, "correct": 53})["reliable"] is False
    assert "unreliable" in label_gate({**audit, "correct": 53})["reason"]
    assert label_gate({**audit, "correct": 54}) == {"reliable": True, "reason": None}


def test_pipeline_writes_outputs_and_blocks_headlines_without_a_label_audit(tmp_path):
    raw = make_raw(drop_court="Bombay", drop=0.35, seed=3)
    pending = {"n": 60, "seed": 2026, "min_correct": 54, "correct": None, "arguable": None, "wrong": None}
    report = run_ibps_audit(raw, CFG, tmp_path, data_sha256="abc", label_audit=pending)
    assert report["findings"]["robust"] == ["Bombay"] and report["findings"]["headline"] == []
    assert report["label_audit"]["reliable"] is None
    assert report["counts"]["eligible"] == len(raw) and report["data_sha256"] == "abc"
    for name in ("ibps_report.json", "court_tests.csv", "group_overview.csv", "exclusions.json"):
        assert (tmp_path / name).exists()
    assert any("Headline findings are blocked" in c for c in report["caveats"])


def test_pipeline_allows_headlines_when_the_label_audit_passes(tmp_path):
    raw = make_raw(drop_court="Bombay", drop=0.35, seed=3)
    passed = {"n": 60, "seed": 2026, "min_correct": 54, "correct": 57, "arguable": 2, "wrong": 1}
    report = run_ibps_audit(raw, CFG, tmp_path, label_audit=passed)
    assert report["findings"]["headline"] == ["Bombay"] and report["label_audit"]["reliable"] is True


def test_outputs_are_aggregate_only_and_pass_the_guardrails(tmp_path):
    raw = make_raw(drop_court="Bombay", drop=0.35, seed=3)
    run_ibps_audit(raw, CFG, tmp_path)
    text = (tmp_path / "ibps_report.json").read_text(encoding="utf-8")
    json.loads(text)  # strict JSON, no NaN
    assert "NaN" not in text
    lowered = text.lower()
    assert not [p for p in FORBIDDEN_PHRASES if p in lowered]
    for cnr in raw["CNR"].head(20):
        assert cnr not in text
    for csv in ("court_tests.csv", "group_overview.csv"):
        assert "ibps_" not in (tmp_path / csv).read_text(encoding="utf-8")


def test_rerun_is_deterministic_and_clears_stale_outputs(tmp_path):
    raw = make_raw(seed=1)
    (tmp_path / "ibps_report.json").write_text("stale", encoding="utf-8")
    a = run_ibps_audit(raw, CFG, tmp_path / "a")
    b = run_ibps_audit(raw.sample(frac=1.0, random_state=2).reset_index(drop=True), CFG, tmp_path / "b")
    assert a["courts"] == b["courts"] and a["power"] == b["power"]
    assert a["outputs_sha256"]["court_tests.csv"] == b["outputs_sha256"]["court_tests.csv"]
    run_ibps_audit(raw, CFG, tmp_path)
    assert (tmp_path / "ibps_report.json").read_text(encoding="utf-8") != "stale"


def test_empty_eligibility_raises(tmp_path):
    raw = make_raw(n_per_court=5).assign(outcome="withdrawn")
    with pytest.raises(ValueError, match="no eligible cases"):
        run_ibps_audit(raw, CFG, tmp_path)


def test_the_recorded_label_audit_is_below_the_bar_so_headlines_are_blocked_by_default(tmp_path):
    from bail_auditor.ibps.audit import LABEL_AUDIT

    assert (LABEL_AUDIT["correct"], LABEL_AUDIT["arguable"], LABEL_AUDIT["wrong"]) == (53, 6, 1)
    assert LABEL_AUDIT["correct"] + LABEL_AUDIT["arguable"] + LABEL_AUDIT["wrong"] == LABEL_AUDIT["n"]
    gate = label_gate(LABEL_AUDIT)
    assert gate["reliable"] is False and "unreliable" in gate["reason"]
    report = run_ibps_audit(make_raw(drop_court="Bombay", drop=0.35, seed=3), CFG, tmp_path)
    assert report["findings"]["robust"] == ["Bombay"] and report["findings"]["headline"] == []
