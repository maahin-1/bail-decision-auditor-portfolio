import pytest

from bail_auditor.awsdata.abreport import ab_report


def std(rates: dict, spread: float) -> dict:
    return {"table": [{"court": c, "adjusted_rate": r} for c, r in rates.items()], "spread": {"point": spread}}


FOUR_B = std({"Allahabad": 0.885, "Uttarakhand": 0.831, "Jharkhand": 0.814, "Kerala": 0.764}, 0.121)


def test_rule_comparison_reports_both_rates_and_flags_a_difference_above_three_points():
    five_b = std({"Allahabad": 0.885, "Uttarakhand": 0.831, "Jharkhand": 0.814, "Kerala": 0.764, "Rajasthan": 0.80}, 0.121)
    five_a = std({"Allahabad": 0.885, "Uttarakhand": 0.831, "Jharkhand": 0.814, "Kerala": 0.774, "Rajasthan": 0.84}, 0.111)
    out = ab_report(FOUR_B, five_b, five_a)
    assert out["bail_type_rule"]["rajasthan_rule_b"] == 0.80 and out["bail_type_rule"]["rajasthan_rule_a"] == 0.84
    assert out["bail_type_rule"]["difference_points"] == pytest.approx(4.0) and out["bail_type_rule"]["sensitive_to_rule"] is True
    assert out["bail_type_rule"]["gap_rule_b"] == 0.121 and out["bail_type_rule"]["gap_rule_a"] == 0.111


def test_a_difference_of_exactly_three_points_is_not_flagged():
    base = {"Allahabad": 0.885, "Uttarakhand": 0.831, "Jharkhand": 0.814, "Kerala": 0.764}
    five_b = std({**base, "Rajasthan": 0.80}, 0.09)
    five_a = std({**base, "Rajasthan": 0.83}, 0.09)
    assert ab_report(FOUR_B, five_b, five_a)["bail_type_rule"]["sensitive_to_rule"] is False


def test_court_set_comparison_flags_any_of_the_four_courts_moving_more_than_one_point():
    five_b = std({"Allahabad": 0.8951, "Uttarakhand": 0.831, "Jharkhand": 0.814, "Kerala": 0.764, "Rajasthan": 0.80}, 0.131)
    out = ab_report(FOUR_B, five_b, five_b)["court_set"]
    assert out["changes_other_courts"] is True
    assert out["courts"]["Allahabad"]["change_points"] == pytest.approx(1.01) and out["courts"]["Kerala"]["change_points"] == pytest.approx(0.0)
    assert out["gap_four_courts"] == 0.121 and out["gap_five_courts"] == 0.131
    small = std({"Allahabad": 0.889, "Uttarakhand": 0.831, "Jharkhand": 0.814, "Kerala": 0.764, "Rajasthan": 0.80}, 0.125)
    assert ab_report(FOUR_B, small, small)["court_set"]["changes_other_courts"] is False


def test_a_missing_court_is_refused():
    two = std({"Allahabad": 0.885, "Kerala": 0.764}, 0.1)
    no_raj = std({"Allahabad": 0.885, "Kerala": 0.764}, 0.1)
    with pytest.raises(ValueError, match="Rajasthan"):
        ab_report(two, no_raj, no_raj)
    gone = std({"Allahabad": 0.885, "Rajasthan": 0.8}, 0.1)
    with pytest.raises(ValueError, match="Kerala"):
        ab_report(two, gone, gone)
