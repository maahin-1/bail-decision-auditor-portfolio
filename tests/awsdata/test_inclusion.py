import pandas as pd
import pytest

from bail_auditor.awsdata.auditframe import build_audit_frame_v2
from bail_auditor.awsdata.inclusion import INCLUDES_UNKNOWN, POLICIES, SCREENED, eligible_orders


def features(states):
    rows = []
    for i, state in enumerate(states):
        rows.append(dict(cnr=f"c{i}", court="Orissa High Court", bench="b", year=2022, decided=pd.Timestamp("2022-05-05") + pd.Timedelta(days=i),
                         mapped="granted" if i % 2 else "denied", bail_type="regular", sections="IPC:302", n_chars=900, custody_days=None,
                         cancellation_status=state))
    return pd.DataFrame(rows)


def test_a_table_without_status_is_refused_unless_the_caller_says_it_is_historical():
    table = features(["false"]).drop(columns=["cancellation_status"])
    with pytest.raises(ValueError, match="no cancellation_status"):
        build_audit_frame_v2(table)
    assert build_audit_frame_v2(table, legacy_assumed_false=True)["bail_cancellation_case"].eq(False).all()


def test_status_maps_to_true_false_and_missing_in_the_frame():
    frame = build_audit_frame_v2(features(["true", "false", "unknown"]))
    values = list(frame["bail_cancellation_case"])
    assert values[0] is True or values[0] == True  # noqa: E712
    assert values[1] == False and pd.isna(values[2])  # noqa: E712


def test_screened_population_drops_cancellation_and_unknown_and_says_why():
    frame = build_audit_frame_v2(features(["false", "true", "unknown", "false"]))
    kept, record = eligible_orders(frame, SCREENED)
    assert len(kept) == 2 and record["eligible"] == 2
    assert record["excluded"] == {"bail_cancellation_case": 1, "bail_cancellation_unknown": 1}
    assert record["unknown_status_in_frame"] == 1 and record["unknown_status_admitted"] == 0


def test_includes_unknown_admits_unknown_on_purpose_and_counts_it_but_never_a_cancellation_cue():
    frame = build_audit_frame_v2(features(["false", "true", "unknown", "false"]))
    kept, record = eligible_orders(frame, INCLUDES_UNKNOWN)
    assert len(kept) == 3 and record["unknown_status_admitted"] == 1 and record["excluded"] == {"bail_cancellation_case": 1}
    assert kept["bail_cancellation_case"].isna().sum() == 1             # the frame itself still says unknown


def test_unknown_policy_name_is_refused_and_both_policies_are_described():
    frame = build_audit_frame_v2(features(["false"]))
    with pytest.raises(ValueError):
        eligible_orders(frame, "everything")
    assert set(POLICIES) == {SCREENED, INCLUDES_UNKNOWN} and all(POLICIES.values())
