import pytest

from bail_auditor.awsdata.selection import corrected_rate


def test_the_point_estimate_adds_the_sample_shares_of_the_unrecorded_orders_to_the_recorded_counts():
    out = corrected_rate(granted=100, denied=100, unrecorded=100, sample={"granted": 10, "denied": 0, "unclear": 0})
    assert out["labelled_only_rate"] == pytest.approx(0.5)
    assert out["corrected_rate"] == pytest.approx(200 / 300)
    assert out["decided_share_of_unrecorded"] == pytest.approx(1.0)


def test_unclear_orders_in_the_sample_carry_no_decision_and_stay_out_of_the_rate():
    out = corrected_rate(granted=100, denied=100, unrecorded=100, sample={"granted": 5, "denied": 0, "unclear": 5})
    assert out["corrected_rate"] == pytest.approx(150 / 250)
    assert out["decided_share_of_unrecorded"] == pytest.approx(0.5)


def test_interval_surrounds_the_estimate_is_reproducible_and_narrows_with_a_larger_sample():
    small = corrected_rate(1000, 1000, 5000, {"granted": 12, "denied": 4, "unclear": 4}, seed=3)
    again = corrected_rate(1000, 1000, 5000, {"granted": 12, "denied": 4, "unclear": 4}, seed=3)
    large = corrected_rate(1000, 1000, 5000, {"granted": 120, "denied": 40, "unclear": 40}, seed=3)
    assert small == again
    assert small["ci_low"] < small["corrected_rate"] < small["ci_high"]
    assert (large["ci_high"] - large["ci_low"]) < (small["ci_high"] - small["ci_low"])


def test_no_unrecorded_orders_leaves_the_rate_unchanged_with_a_degenerate_interval():
    out = corrected_rate(300, 100, 0, {"granted": 0, "denied": 0, "unclear": 0})
    assert out["corrected_rate"] == pytest.approx(0.75) and out["ci_low"] == pytest.approx(0.75) == out["ci_high"]


def test_an_empty_sample_with_unrecorded_orders_is_refused():
    with pytest.raises(ValueError, match="sample"):
        corrected_rate(100, 100, 50, {"granted": 0, "denied": 0, "unclear": 0})


def test_only_aggregate_numbers_come_back():
    out = corrected_rate(10, 10, 10, {"granted": 1, "denied": 1, "unclear": 1})
    assert set(out) == {"labelled_only_rate", "corrected_rate", "ci_low", "ci_high", "decided_share_of_unrecorded", "n_sample"}
