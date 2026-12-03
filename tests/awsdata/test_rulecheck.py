import pytest

from bail_auditor.awsdata.rulecheck import score_rule_check


def labels(granted, denied=0, unclear=0):
    return ["granted"] * granted + ["denied"] * denied + ["unclear"] * unclear


def test_all_bars_met_adopts_the_rule():
    out = score_rule_check(labels(150), second_agree=20, second_n=20)
    assert out["adopted"] is True and out["granted"] == 150 and out["n"] == 150
    assert out["wilson_low"] > 0.97 and all(out["bars"].values())


def test_exactly_143_granted_with_two_denied_still_passes_but_one_fewer_fails():
    ok = score_rule_check(labels(143, denied=2, unclear=5), 19, 20)
    assert ok["adopted"] is True and ok["bars"]["share_at_least_95"] is True
    short = score_rule_check(labels(142, denied=2, unclear=6), 19, 20)
    assert short["adopted"] is False and short["bars"]["share_at_least_95"] is False


def test_three_denied_fails_even_with_a_high_granted_share():
    out = score_rule_check(labels(145, denied=3, unclear=2), 20, 20)
    assert out["bars"]["denied_at_most_2"] is False and out["adopted"] is False


def test_the_wilson_lower_bound_bar_is_applied_on_its_own():
    out = score_rule_check(labels(95, unclear=5), 20, 20)                 # 95% of 100 passes the point bar only
    assert out["bars"]["share_at_least_95"] is True and out["wilson_low"] < 0.90
    assert out["bars"]["wilson_low_at_least_90"] is False and out["adopted"] is False


def test_the_second_reader_must_confirm_at_least_18_of_20_random_granted_items():
    assert score_rule_check(labels(150), 18, 20)["adopted"] is True
    low = score_rule_check(labels(150), 17, 20)
    assert low["bars"]["second_reader_at_least_18_of_20"] is False and low["adopted"] is False


def test_a_second_reader_sample_other_than_20_is_refused():
    with pytest.raises(ValueError, match="20"):
        score_rule_check(labels(150), 10, 10)


def test_unknown_or_missing_labels_are_refused():
    with pytest.raises(ValueError, match="label"):
        score_rule_check(labels(149) + ["maybe"], 20, 20)
    with pytest.raises(ValueError, match="no labels"):
        score_rule_check([], 20, 20)


def test_only_counts_and_flags_come_back():
    out = score_rule_check(labels(150), 20, 20)
    assert set(out) == {"n", "granted", "denied", "unclear", "share_granted", "wilson_low", "second_reader", "bars", "adopted"}
