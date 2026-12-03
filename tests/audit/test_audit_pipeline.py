import json
import math

import pandas as pd
import pytest

from bail_auditor.audit.config import AuditConfig
from bail_auditor.audit.pipeline import run_audit
from bail_auditor.audit.report import FORBIDDEN_KEYS, check_guardrails

CFG = AuditConfig(n_perm=499, power_trials=4, power_n_perm=49, power_drops=(0.3,))


def test_end_to_end_flags_a_planted_region_and_writes_all_outputs(make_audit_frame, tmp_path):
    df = make_audit_frame(n_per_region=90, drop_region="C", drop=0.4, seed=3)
    # add ineligible cases that must be counted, not dropped
    extra = df.head(4).copy()
    extra["case_id"] = [f"x{i}" for i in range(4)]
    extra["bail_type"] = ["Interim", "Interim", "Regular", "Regular"]
    extra["bail_cancellation_case"] = [False, False, True, True]
    unified = pd.concat([df, extra], ignore_index=True)
    report = run_audit(unified, CFG, tmp_path)

    assert report["n_cases"] == len(unified)
    assert report["exclusions"]["eligible"] == len(df)
    assert report["exclusions"]["excluded"]["bail_type_not_regular_or_anticipatory"] == 2
    assert report["exclusions"]["excluded"]["bail_cancellation_case"] == 2
    assert report["findings"]["robust"] == ["C"]
    assert set(report["findings"]["cases_in_flagged_regions"]["robust"]) == {"C"}
    assert report["findings"]["sensitive"] == [] and report["peeling_converged"] is True
    # fixture Narcotics cases carry no IPC section, so they are the tier-unknown ones
    assert report["tier_unknown_by_crime_type"] == {"Narcotics": int((df["crime_type"] == "Narcotics").sum())}
    assert any("quantity class" in c for c in report["caveats"])
    for name in ("groups.csv", "exclusions.json", "region_tests.csv", "group_overview.csv",
                 "annotation_summary.csv", "annotation_mismatches.csv", "consistency_report.json"):
        assert (tmp_path / name).exists(), name
    groups = pd.read_csv(tmp_path / "groups.csv")
    assert "outcome" not in groups.columns and len(groups) == len(unified)
    assert groups["eligible"].sum() == len(df)
    text = (tmp_path / "consistency_report.json").read_text(encoding="utf-8")
    loaded = json.loads(text, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))
    assert loaded["power"]["eligible_regions"] == 4 and "robust_power" in next(iter(loaded["power"]["drops"].values()))
    assert loaded["caveats"] and "detect" in " ".join(loaded["caveats"]).lower()
    assert set(loaded["outputs_sha256"]) >= {"groups.csv", "region_tests.csv"}


def test_report_is_deterministic(make_audit_frame, tmp_path):
    df = make_audit_frame(n_per_region=60, seed=2)
    a = run_audit(df, CFG, tmp_path / "a")
    b = run_audit(df.sample(frac=1.0, random_state=1).reset_index(drop=True), CFG, tmp_path / "b")
    assert a["regions"] == b["regions"] and a["power"] == b["power"]
    assert a["outputs_sha256"] == b["outputs_sha256"] and a["data_sha256"] == b["data_sha256"]
    assert a["outputs_sha256"]["region_tests.csv"] == b["outputs_sha256"]["region_tests.csv"]


def test_no_eligible_cases_raises_and_leaves_no_stale_report(make_audit_frame, tmp_path):
    good = make_audit_frame(n_per_region=40, seed=1)
    run_audit(good, CFG, tmp_path)
    assert (tmp_path / "consistency_report.json").exists()
    bad = good.assign(bail_type="Interim")
    with pytest.raises(ValueError):
        run_audit(bad, CFG, tmp_path)
    assert not (tmp_path / "consistency_report.json").exists()


def test_missing_required_columns_raise_and_clear_stale_outputs(make_audit_frame, tmp_path):
    run_audit(make_audit_frame(n_per_region=40, seed=1), CFG, tmp_path)
    assert (tmp_path / "consistency_report.json").exists()
    with pytest.raises(ValueError):
        run_audit(make_audit_frame().drop(columns=["region"]), CFG, tmp_path)
    assert not (tmp_path / "consistency_report.json").exists()
    assert not (tmp_path / "groups.csv").exists()


def test_groups_csv_is_sorted_by_case_id_and_independent_of_row_order(make_audit_frame, tmp_path):
    df = make_audit_frame(n_per_region=40, seed=1)
    run_audit(df, CFG, tmp_path / "a")
    run_audit(df.sample(frac=1.0, random_state=3).reset_index(drop=True), CFG, tmp_path / "b")
    assert (tmp_path / "a" / "groups.csv").read_bytes() == (tmp_path / "b" / "groups.csv").read_bytes()


def test_outputs_contain_no_forbidden_keys_or_predictive_phrases(make_audit_frame, tmp_path):
    report = run_audit(make_audit_frame(n_per_region=60, seed=4), CFG, tmp_path)
    check_guardrails(report)  # does not raise
    blob = " ".join(p.read_text(encoding="utf-8").lower() for p in tmp_path.glob("*") if p.suffix in {".csv", ".json"})
    for key in FORBIDDEN_KEYS:
        assert key not in blob
    for phrase in ("likely to", "will be granted", "will be denied", "your case", "your client", "this case"):
        assert phrase not in blob


def test_guardrail_check_rejects_forbidden_content():
    with pytest.raises(ValueError):
        check_guardrails({"nested": [{"judge": "x"}]})
    with pytest.raises(ValueError):
        check_guardrails({"judge_name": "x"})
    with pytest.raises(ValueError):
        check_guardrails({"note": "This applicant is likely to get bail"})


def test_json_has_no_nan(make_audit_frame, tmp_path):
    report = run_audit(make_audit_frame(n_per_region=60, seed=4), CFG, tmp_path)
    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, float):
            assert math.isfinite(x)
    walk(json.loads((tmp_path / "consistency_report.json").read_text(encoding="utf-8")))
