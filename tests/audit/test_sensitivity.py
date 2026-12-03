import numpy as np
import pandas as pd

from bail_auditor.audit.config import AuditConfig
from bail_auditor.audit.sensitivity import classify_status, run_region_audit

CFG = AuditConfig(n_perm=499)


def test_classify_status_rules():
    ok = (True, True, "stricter")
    assert classify_status(False, "stricter", [ok, ok]) == "not flagged"
    assert classify_status(True, "stricter", [ok, ok]) == "robust"
    assert classify_status(True, "stricter", [ok, (True, False, "stricter")]) == "sensitive"
    assert classify_status(True, "stricter", [ok, (True, True, "more lenient")]) == "sensitive"
    # a check that could not test the region is 'untestable', not a failure
    assert classify_status(True, "stricter", [ok, (False, False, None)]) == "untestable"
    # a failed check outranks an untestable one
    assert classify_status(True, "stricter", [(True, False, "stricter"), (False, False, None)]) == "sensitive"
    # no headline finding from a main analysis that did not converge
    assert classify_status(True, "stricter", [ok, ok], main_converged=False) == "sensitive"


def _prep(df):
    return df.assign(outcome_bin=(df["outcome"] == "bail_granted").astype(int))


def test_planted_drop_is_robust(make_audit_frame):
    df = _prep(make_audit_frame(n_per_region=90, drop_region="C", drop=0.4, seed=3))
    res = run_region_audit(df, CFG)
    row = res["regions"].set_index("region").loc["C"]
    assert row["status"] == "robust" and row["direction"] == "stricter"
    others = res["regions"].set_index("region").drop("C")
    assert (others["status"] == "not flagged").all()
    assert res["tier_dropped"] == int((df["crime_type"] == "Narcotics").sum())


def test_no_effect_gives_no_robust_flag(make_audit_frame):
    df = _prep(make_audit_frame(n_per_region=90, seed=5))
    res = run_region_audit(df, CFG)
    assert (res["regions"]["status"] != "robust").all()


def test_tier_analysis_that_cannot_test_a_region_makes_it_sensitive(make_audit_frame):
    df = _prep(make_audit_frame(n_per_region=90, drop_region="C", drop=0.4, seed=3))
    # strip IPC sections from every region-C case: its tier analysis cannot be run for C
    df.loc[df["region"] == "C", "offense_sections"] = ""
    res = run_region_audit(df, CFG)
    row = res["regions"].set_index("region").loc["C"]
    assert bool(row["flagged"]) and not bool(row["tier_tested"]) and row["status"] == "untestable"
    assert row["tier_n"] == 0


def test_region_audit_never_reads_the_outcome_label_column(make_audit_frame):
    df = _prep(make_audit_frame(n_per_region=60, seed=1)).drop(columns=["outcome"])
    assert not run_region_audit(df, CFG)["regions"].empty
