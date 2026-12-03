import numpy as np
import pandas as pd
import pytest

from bail_auditor.audit.config import AuditConfig
from bail_auditor.audit.eligibility import (
    EXCLUSION_REASONS,
    classify_eligibility,
    exclusion_summary,
)


def _row(**over):
    row = dict(
        case_id="bail1200_1", source_dataset="bail1200", outcome="bail_granted",
        bail_cancellation_case=False, bail_type="Regular", crime_type="Murder", region="Delhi",
    )
    row.update(over)
    return row


def test_config_defaults_are_the_preregistered_values():
    cfg = AuditConfig()
    assert (cfg.min_region_cases, cfg.min_group_cases, cfg.q, cfg.n_perm, cfg.seed) == (20, 5, 0.05, 9999, 7)
    assert (cfg.power_trials, cfg.power_n_perm, cfg.power_drops) == (100, 999, (0.10, 0.20, 0.30))


def test_each_exclusion_reason_is_assigned_once_in_priority_order():
    df = pd.DataFrame([
        _row(case_id="ok"),
        _row(case_id="ildc", source_dataset="ildc"),
        _row(case_id="cancel", bail_cancellation_case=True),
        _row(case_id="cancel_unknown", bail_cancellation_case=None),
        _row(case_id="interim", bail_type="Interim"),
        _row(case_id="nocrime", crime_type=None),
        _row(case_id="blankcrime", crime_type="  "),
        _row(case_id="noregion", region=np.nan),
        _row(case_id="badoutcome", outcome="bail_pending"),
        _row(case_id="two_reasons", source_dataset="ildc", bail_type="Interim"),
    ])
    elig = classify_eligibility(df, AuditConfig())
    got = dict(zip(elig["case_id"], elig["exclusion_reason"]))
    assert got == {
        "ok": "", "ildc": "not_bail1200", "cancel": "bail_cancellation_case",
        "cancel_unknown": "bail_cancellation_unknown",
        "interim": "bail_type_not_regular_or_anticipatory", "nocrime": "missing_crime_type",
        "blankcrime": "missing_crime_type", "noregion": "missing_region",
        "badoutcome": "invalid_outcome", "two_reasons": "not_bail1200",
    }
    assert elig["eligible"].tolist() == [r == "" for r in elig["exclusion_reason"]]


def test_string_booleans_from_csv_round_trip_are_understood():
    df = pd.DataFrame([_row(case_id="a", bail_cancellation_case="True"),
                       _row(case_id="b", bail_cancellation_case="False")])
    got = dict(zip(*[classify_eligibility(df, AuditConfig())[c] for c in ("case_id", "exclusion_reason")]))
    assert got == {"a": "bail_cancellation_case", "b": ""}


def test_summary_accounts_for_every_case_and_lists_all_reasons():
    df = pd.DataFrame([_row(case_id="ok"), _row(case_id="x", bail_type="Interim")])
    summary = exclusion_summary(classify_eligibility(df, AuditConfig()))
    assert summary["total"] == 2 and summary["eligible"] == 1
    assert set(summary["excluded"]) == set(EXCLUSION_REASONS)
    assert summary["eligible"] + sum(summary["excluded"].values()) == summary["total"]


def test_summary_raises_when_accounting_is_broken():
    bad = pd.DataFrame({"case_id": ["a"], "exclusion_reason": ["made_up"], "eligible": [False]})
    with pytest.raises(ValueError):
        exclusion_summary(bad)


def test_eligible_sources_default_is_bail1200_and_can_be_widened_without_touching_other_rules():
    assert AuditConfig().eligible_sources == ("bail1200",)
    frame = pd.DataFrame([_row(case_id="a", source_dataset="aws_hc"), _row(case_id="b")])
    default = classify_eligibility(frame, AuditConfig())
    assert list(default["exclusion_reason"]) == ["not_bail1200", ""]
    widened = classify_eligibility(frame, AuditConfig(eligible_sources=("aws_hc",)))
    assert list(widened["exclusion_reason"]) == ["", "not_bail1200"]
    still_strict = classify_eligibility(
        pd.DataFrame([_row(case_id="c", source_dataset="aws_hc", bail_type="Unspecified")]),
        AuditConfig(eligible_sources=("aws_hc",)),
    )
    assert list(still_strict["exclusion_reason"]) == ["bail_type_not_regular_or_anticipatory"]
