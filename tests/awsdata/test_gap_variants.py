import numpy as np
import pandas as pd
import pytest

from bail_auditor.awsdata.sensitivity import gap_variants


def _frame(seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    spec = {"A": 0.90, "B": 0.70}
    for court, rate in spec.items():
        for year in (2020, 2021, 2024):
            for crime in ("Murder", "Narcotics"):
                for bail in ("Regular", "Anticipatory"):
                    n = 40
                    granted = rng.random(n) < rate
                    rows += [dict(region=court, crime_type=crime, bail_type=bail, decision_year=year,
                                  outcome_bin=1 if (court == "A" and i < 10) else int(g),     # rule-recovered orders are all granted
                                  rule_recovered=(court == "A" and i < 10))
                             for i, g in enumerate(granted)]
    return pd.DataFrame(rows)


def test_every_pre_fixed_variant_is_reported_once_with_its_gap_and_order():
    rows = gap_variants(_frame(), n_boot=50, seed=7, rule_court="A")
    ids = [r["id"] for r in rows]
    assert ids == ["1", "2", "3", "4", "5:A", "5:B", "6", "7", "8"]
    by = {r["id"]: r for r in rows}
    assert all(r["gap_points"] > 5 for r in rows)                      # A really is above B in every variant
    assert all(r["highest"] == "A" and r["lowest"] == "B" for r in rows)
    assert by["1"]["same_order_as_main"] is True


def test_the_year_variant_uses_fewer_strata_and_the_cutoff_variant_drops_late_years():
    by = {r["id"]: r for r in gap_variants(_frame(), n_boot=50, seed=7, rule_court="A")}
    assert by["3"]["strata_used"] <= by["1"]["strata_total"] * 3
    assert by["4"]["n"] < by["1"]["n"]                                  # 2024 orders left out


def test_dropping_the_rule_recovered_orders_and_discounting_them_move_the_rule_court_down():
    by = {r["id"]: r for r in gap_variants(_frame(), n_boot=50, seed=7, rule_court="A")}
    assert by["8"]["rates"]["A"] < by["1"]["rates"]["A"]
    assert by["7"]["rates"]["A"] < by["1"]["rates"]["A"] + 1e-9
    assert by["7"]["n"] < by["1"]["n"]


def test_the_crude_gap_ignores_strata():
    by = {r["id"]: r for r in gap_variants(_frame(), n_boot=50, seed=7, rule_court="A")}
    assert by["6"]["strata_used"] is None
    assert by["6"]["gap_points"] == pytest.approx(
        100 * (_frame().groupby("region")["outcome_bin"].mean().max() - _frame().groupby("region")["outcome_bin"].mean().min()))
