import numpy as np
import pandas as pd
import pytest

from bail_auditor.awsdata.standardize import standardized_rates


def _cases(spec, seed=0):
    """spec: {(court, crime, bail): (n, grant_rate)} -> eligible-style frame."""
    rng = np.random.default_rng(seed)
    rows = []
    for (court, crime, bail), (n, rate) in spec.items():
        grants = rng.random(n) < rate
        rows += [dict(region=court, crime_type=crime, bail_type=bail, outcome_bin=int(g)) for g in grants]
    return pd.DataFrame(rows)


def test_equal_within_stratum_rates_give_equal_adjusted_rates_even_when_crude_rates_differ():
    # Court A is mostly easy cases, court B mostly hard ones; inside each stratum they behave the same.
    spec = {
        ("A", "Murder", "Regular"): (100, 0.30), ("A", "Fraud or Cheating", "Regular"): (900, 0.90),
        ("B", "Murder", "Regular"): (900, 0.30), ("B", "Fraud or Cheating", "Regular"): (100, 0.90),
    }
    out = standardized_rates(_cases(spec, 1), n_boot=300, seed=7)
    table = out["table"].set_index("court")
    assert table.loc["A", "crude_rate"] > table.loc["B", "crude_rate"] + 0.3
    assert abs(table.loc["A", "adjusted_rate"] - table.loc["B", "adjusted_rate"]) < 0.06
    assert out["spread"]["point"] < 0.06


def test_a_real_difference_inside_every_stratum_shows_in_the_adjusted_rates_and_the_interval_excludes_zero_spread():
    spec = {(c, k, "Regular"): (400, r) for c, r in (("A", 0.9), ("B", 0.6)) for k in ("Murder", "Narcotics")}
    out = standardized_rates(_cases(spec, 2), n_boot=300, seed=7)
    table = out["table"].set_index("court")
    assert table.loc["A", "adjusted_rate"] == pytest.approx(0.9, abs=0.04)
    assert table.loc["B", "adjusted_rate"] == pytest.approx(0.6, abs=0.04)
    assert out["spread"]["ci_low"] > 0.2
    low, high = table.loc["A", ["ci_low", "ci_high"]]
    assert low < table.loc["A", "adjusted_rate"] < high


def test_strata_outside_the_common_support_are_dropped_for_every_court_and_reported():
    spec = {
        ("A", "Murder", "Regular"): (50, 0.5), ("B", "Murder", "Regular"): (50, 0.5),
        ("A", "Narcotics", "Regular"): (50, 0.5), ("B", "Narcotics", "Regular"): (3, 0.5),   # B too thin: dropped for both
        ("A", "Kidnapping", "Regular"): (40, 0.5),                                         # B has none: dropped for both
    }
    out = standardized_rates(_cases(spec, 3), n_boot=100, seed=7, min_cell=5)
    assert out["support"]["strata_used"] == 1 and out["support"]["strata_total"] == 3
    table = out["table"].set_index("court")
    assert table.loc["A", "n_in_support"] == 50 and table.loc["B", "n_in_support"] == 50
    assert table.loc["A", "n"] == 140 and table.loc["B", "n"] == 53


def test_same_seed_same_answer_and_no_case_level_data_in_the_output():
    spec = {(c, "Murder", "Regular"): (60, 0.5) for c in "AB"}
    frame = _cases(spec, 4)
    a, b = standardized_rates(frame, n_boot=100, seed=7), standardized_rates(frame, n_boot=100, seed=7)
    assert a["table"].equals(b["table"]) and a["spread"] == b["spread"]
    assert set(a["table"].columns) == {"court", "n", "n_in_support", "crude_rate", "adjusted_rate", "ci_low", "ci_high"}


def test_no_common_support_raises_instead_of_returning_nonsense():
    spec = {("A", "Murder", "Regular"): (40, 0.5), ("B", "Narcotics", "Regular"): (40, 0.5)}
    with pytest.raises(ValueError, match="common support"):
        standardized_rates(_cases(spec, 5), n_boot=50, seed=7)


from bail_auditor.awsdata.standardize import cluster_intervals


def _yearly(courts, years, base, swing, per_cell=60, seed=0):
    """Each court has its own grant rate that drifts by year; same strata everywhere."""
    rng = np.random.default_rng(seed)
    rows = []
    for court, level in courts.items():
        for year in years:
            rate = float(np.clip(level + swing * rng.standard_normal(), 0.05, 0.95))
            for crime in ("Murder", "Narcotics"):
                rows += [dict(region=court, crime_type=crime, bail_type="Regular", decision_year=year, outcome_bin=int(rng.random() < rate))
                         for _ in range(per_cell)]
    return pd.DataFrame(rows)


def test_year_to_year_swings_make_the_cluster_interval_wider_than_the_binomial_one():
    frame = _yearly({"A": 0.8, "B": 0.6}, range(2020, 2026), 0.7, swing=0.15, seed=11)
    binomial = standardized_rates(frame, n_boot=500, seed=7)
    cluster = cluster_intervals(frame, n_boot=500, seed=7)
    assert cluster["spread"]["ci_high"] - cluster["spread"]["ci_low"] > 1.5 * (binomial["spread"]["ci_high"] - binomial["spread"]["ci_low"])
    row = cluster["table"].set_index("court").loc["A"]
    assert row["ci_low"] < binomial["table"].set_index("court").loc["A", "adjusted_rate"] < row["ci_high"]
    assert cluster["n_clusters"] == {"A": 6, "B": 6}


def test_cluster_interval_is_reproducible_and_carries_no_case_level_data():
    frame = _yearly({"A": 0.8, "B": 0.6}, range(2021, 2025), 0.7, swing=0.1, seed=3)
    a, b = cluster_intervals(frame, n_boot=200, seed=7), cluster_intervals(frame, n_boot=200, seed=7)
    assert a["table"].equals(b["table"]) and a["spread"] == b["spread"]
    assert set(a["table"].columns) == {"court", "ci_low", "ci_high"}


def test_a_court_with_a_single_year_cannot_be_cluster_resampled():
    frame = _yearly({"A": 0.8, "B": 0.6}, [2023], 0.7, swing=0.0, seed=5)
    with pytest.raises(ValueError, match="at least two"):
        cluster_intervals(frame, n_boot=50, seed=7)


def test_other_strata_can_be_chosen_and_the_reference_can_be_one_courts_own_mix():
    spec = {
        ("A", "Murder", "Regular"): (100, 0.30), ("A", "Fraud or Cheating", "Regular"): (900, 0.90),
        ("B", "Murder", "Regular"): (900, 0.30), ("B", "Fraud or Cheating", "Regular"): (100, 0.90),
    }
    df = _cases(spec, 5)
    own_a = standardized_rates(df, n_boot=50, seed=7, reference="A")
    weights = own_a["support"]["reference_weights"]
    assert weights["Murder|Regular"] == pytest.approx(0.1, abs=0.001)             # A's own share of Murder
    # with A's mix as the reference, A's adjusted rate is its crude rate
    table = own_a["table"].set_index("court")
    assert table.loc["A", "adjusted_rate"] == pytest.approx(table.loc["A", "crude_rate"], abs=1e-9)
    crime_only = standardized_rates(df, n_boot=50, seed=7, strata=["crime_type"])
    assert set(k.split("|")[0] for k in crime_only["support"]["reference_weights"]) == {"Murder", "Fraud or Cheating"}


def test_an_unknown_reference_court_is_refused():
    df = _cases({("A", "Murder", "Regular"): (50, 0.5), ("B", "Murder", "Regular"): (50, 0.5)}, 6)
    with pytest.raises(ValueError):
        standardized_rates(df, n_boot=10, seed=7, reference="C")
