import pytest

from bail_auditor.audit.config import AuditConfig
from bail_auditor.audit.label_review import AGENT_WRONG_LABELS, CLEAR_LABEL_ERRORS, RANDOM_SAMPLE
from bail_auditor.audit.quality import (AGENT_LABEL, LABEL, compare_runs, narcotics_band, narcotics_quantity_groups,
                                        run_agent_label_check, run_quality_checks)


@pytest.mark.parametrize("facts,band", [
    ("He was found in possession of 1.017 kg of charas in a plastic bag.", "commercial"),
    ("The petitioner was arrested with 6.71 grams of heroin along with two others.", "intermediate"),
    ("Police recovered 102 grams of Charas from under the seat.", "intermediate"),
    ("He was driving a truck loaded with 315 kg of ganja.", "commercial"),
    ("A small quantity of ganja (300 g) was seized.", "small"),
    ("Recovered 3 grams of heroin; the prosecution called it a commercial quantity.", "commercial"),
    ("Arrested with 16.4 kg of ephedrine hydrochloride.", "unspecified"),
    ("The accused was found with 500 grams of brown sugar.", "commercial"),
    ("No drug or weight is mentioned here.", "unspecified"),
    (None, "unspecified"),
    # the statute's boundaries: small is LESS than, commercial GREATER than the notified quantity
    ("Recovered exactly 1 kg of charas.", "intermediate"),
    ("Recovered 1.001 kg of charas.", "commercial"),
    ("Recovered 100 grams of charas.", "intermediate"),
    ("Recovered 99 grams of charas.", "small"),
    ("Seized 20 kg of ganja.", "intermediate"),
])
def test_narcotics_band(facts, band):
    assert narcotics_band(facts) == band


def test_quantity_band_only_splits_narcotics_groups(make_audit_frame):
    df = make_audit_frame(n_per_region=6, seed=1)
    df.loc[df["crime_type"] == "Narcotics", "fact_summary"] = "Seized 30 kg of ganja."
    groups = narcotics_quantity_groups(df)
    narcotics = groups[df["crime_type"] == "Narcotics"]
    assert narcotics.str.endswith("| qty:commercial").all()
    assert not groups[df["crime_type"] != "Narcotics"].str.contains("qty:").any()


def test_review_data_is_consistent():
    assert len(CLEAR_LABEL_ERRORS) == 6
    s = RANDOM_SAMPLE
    assert s["correct"] + s["arguable"] + s["wrong"] == s["n"] == 60
    assert len(s["wrong_ids"]) == s["wrong"] and len(s["arguable_ids"]) == s["arguable"]


def test_agent_wrong_labels_contain_the_clear_errors_and_come_from_the_mismatches():
    assert len(AGENT_WRONG_LABELS) == len(set(AGENT_WRONG_LABELS)) == 16
    assert set(CLEAR_LABEL_ERRORS) <= set(AGENT_WRONG_LABELS)


def test_compare_runs_names_every_changed_region():
    base = {"statuses": {"A": "sensitive", "B": "not flagged"}, "flagged_main": ["A"], "robust": []}
    assert compare_runs(base, base) == {"holds": True, "changed": []}
    moved = {"statuses": {"A": "not flagged", "B": "robust"}, "flagged_main": ["B"], "robust": ["B"]}
    assert compare_runs(moved, base) == {"holds": False, "changed": [
        {"region": "A", "from": "sensitive", "to": "not flagged"},
        {"region": "B", "from": "not flagged", "to": "robust"},
    ]}
    # same statuses but a different main flag still does not hold
    flag_only = {"statuses": base["statuses"], "flagged_main": [], "robust": []}
    assert compare_runs(flag_only, base)["holds"] is False


def test_agent_label_check_removes_only_the_listed_cases_and_compares_both_runs(make_audit_frame):
    df = make_audit_frame(n_per_region=40, seed=3)
    df.loc[df.index[0], "case_id"] = AGENT_WRONG_LABELS[0]
    main = {"statuses": {}, "flagged_main": [], "robust": []}
    report = run_agent_label_check(df, AuditConfig(n_perm=199), main, main)
    assert report["label"] == AGENT_LABEL and "POST HOC" in AGENT_LABEL and "2026-11-04" in AGENT_LABEL
    assert report["excluded"] == 1 and report["listed"] == 16 and report["listed_not_eligible"] == 15
    assert set(report["run"]["statuses"]) == {"A", "B", "C", "D"}
    assert report["against_main"]["holds"] is (report["run"]["flagged_main"] == [] and report["run"]["robust"] == []
                                               and not report["run"]["statuses"])
    assert set(report["against_six_excluded"]) == {"holds", "changed"}


def test_quality_checks_run_and_are_labelled(make_audit_frame):
    df = make_audit_frame(n_per_region=40, seed=3)
    report = run_quality_checks(df, AuditConfig(n_perm=199))
    assert report["label"] == LABEL and "POST HOC" in LABEL
    assert set(report) == {"label", "label_errors_excluded", "bns_upper_bound", "narcotics_quantity"}
    assert report["label_errors_excluded"]["excluded"] == 0
    assert report["bns_upper_bound"]["cases_affected"] == 0  # fixture cases are from 2020
    assert set(report["narcotics_quantity"]["statuses"]) == {"A", "B", "C", "D"}
