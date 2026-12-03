import numpy as np

from bail_auditor.audit.config import AuditConfig
from bail_auditor.audit.posthoc import LABEL, era_groups, run_era_analysis, write_era_outputs

CFG = AuditConfig(n_perm=499)


def test_era_groups_split_before_and_after_2024(make_audit_frame):
    df = make_audit_frame(n_per_region=6, seed=1)
    df["decision_year"] = [2019.0, 2024.0, np.nan] * (len(df) // 3)
    got = era_groups(df).str.rsplit(" | ", n=1).str[1].tolist()[:3]
    assert got == ["era:pre-2024", "era:2024+", "era:unknown"]


def test_era_effect_that_looks_regional_disappears_once_era_is_held_fixed(make_audit_frame):
    # Region C is mostly recent cases and recent cases are granted more often: a regional gap
    # that is really an era gap. Main grouping flags C; era-stratified grouping must not.
    rng = np.random.default_rng(4)
    df = make_audit_frame(n_per_region=120, seed=2)
    recent = np.where(df["region"] == "C", rng.random(len(df)) < 0.9, rng.random(len(df)) < 0.1)
    df["decision_year"] = np.where(recent, 2025, 2019)
    df["outcome"] = np.where(rng.random(len(df)) < np.where(recent, 0.85, 0.45), "bail_granted", "bail_denied")
    from bail_auditor.audit.region_test import peeled_region_test
    from bail_auditor.audit.groups import main_groups
    y = (df["outcome"] == "bail_granted").astype(int).to_numpy()
    plain, _ = peeled_region_test(df["case_id"].to_numpy(), y, main_groups(df).to_numpy(),
                                  df["region"].to_numpy(), 20, 499, 7, 0.05)
    assert bool(plain.set_index("region").loc["C", "flagged"])  # confounded by era
    report = run_era_analysis(df, CFG)
    assert "C" not in report["flagged_regions"]


def test_report_is_labelled_post_hoc_and_outputs_are_written_separately(make_audit_frame, tmp_path):
    report = run_era_analysis(make_audit_frame(n_per_region=40, seed=3), CFG)
    assert report["label"] == LABEL and "POST HOC" in report["label"]
    write_era_outputs(report, tmp_path)
    assert (tmp_path / "posthoc_era.json").exists() and (tmp_path / "posthoc_era_tests.csv").exists()
    assert not (tmp_path / "consistency_report.json").exists()
