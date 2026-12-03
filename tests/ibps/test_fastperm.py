import numpy as np
import pandas as pd

from bail_auditor.audit.region_test import stratified_region_test
from bail_auditor.ibps.fastperm import fast_region_test, greedy_peeled_region_test


def _data(seed=0, n=600, drop_region="C", drop=0.3):
    rng = np.random.default_rng(seed)
    regions = rng.choice(["A", "B", "C", "D"], n, p=[0.35, 0.3, 0.2, 0.15])
    strata = rng.choice(["x | R", "y | R", "x | A", "y | A", "z | R"], n)
    base = {"x | R": 0.7, "y | R": 0.5, "x | A": 0.8, "y | A": 0.6, "z | R": 0.4}
    p = np.array([base[s] for s in strata]) - np.where(regions == drop_region, drop, 0.0)
    y = (rng.random(n) < p).astype(int)
    return pd.DataFrame({"case_id": [f"c{i:04d}" for i in range(n)], "y": y, "s": strata, "r": regions})


def _args(df):
    return df["case_id"].to_numpy(), df["y"].to_numpy(), df["s"].to_numpy(), df["r"].to_numpy()


def test_observed_statistics_match_the_reference_implementation_exactly():
    df = _data()
    kw = dict(min_region_cases=20, n_perm=499, seed=7, q=0.05)
    slow, slow_ins = stratified_region_test(*_args(df), **kw)
    fast, fast_ins = fast_region_test(*_args(df), **kw)
    assert slow_ins == fast_ins == []
    cols = ["region", "n", "observed_grants", "expected_grants", "observed_rate", "expected_rate", "diff_pp",
            "direction"]
    pd.testing.assert_frame_equal(slow[cols].reset_index(drop=True), fast[cols].reset_index(drop=True))


def test_p_values_agree_with_the_reference_within_monte_carlo_error():
    df = _data(seed=2)
    kw = dict(min_region_cases=20, n_perm=3999, seed=11, q=0.05)
    slow, _ = stratified_region_test(*_args(df), **kw)
    fast, _ = fast_region_test(*_args(df), **kw)
    assert np.allclose(slow["p"], fast["p"], atol=0.04)
    assert list(slow["flagged"]) == list(fast["flagged"])


def test_exclusion_from_the_reference_matches_the_reference_implementation():
    df = _data(seed=5)
    kw = dict(min_region_cases=20, n_perm=999, seed=3, q=0.05, exclude_from_reference=("C",))
    slow, _ = stratified_region_test(*_args(df), **kw)
    fast, _ = fast_region_test(*_args(df), **kw)
    cols = ["region", "expected_grants", "diff_pp"]
    pd.testing.assert_frame_equal(slow[cols].reset_index(drop=True), fast[cols].reset_index(drop=True))
    assert np.allclose(slow["p"], fast["p"], atol=0.07)


def test_result_does_not_depend_on_row_order_and_is_reproducible():
    df = _data(seed=1)
    kw = dict(min_region_cases=20, n_perm=999, seed=7, q=0.05)
    a, _ = fast_region_test(*_args(df), **kw)
    b, _ = fast_region_test(*_args(df.sample(frac=1.0, random_state=4)), **kw)
    c, _ = fast_region_test(*_args(df), **kw)
    pd.testing.assert_frame_equal(a, b)
    pd.testing.assert_frame_equal(a, c)


def test_small_regions_are_reported_as_insufficient_but_stay_in_the_reference():
    df = _data(seed=3)
    df.loc[df.index[:5], "r"] = "tiny"
    table, insufficient = fast_region_test(*_args(df), min_region_cases=20, n_perm=199, seed=7, q=0.05)
    assert insufficient == ["tiny"] and "tiny" not in set(table["region"])


def test_no_testable_region_returns_an_empty_table():
    df = _data(n=40)
    table, insufficient = fast_region_test(*_args(df), min_region_cases=500, n_perm=99, seed=7, q=0.05)
    assert table.empty and len(insufficient) == 4


def test_greedy_peeling_isolates_one_outlier_and_converges():
    df = _data(seed=6, n=1500, drop=0.4)
    table, _ = greedy_peeled_region_test(*_args(df), min_region_cases=20, n_perm=999, seed=7, q=0.05)
    assert table.loc[table["flagged"], "region"].tolist() == ["C"]
    assert bool(table["converged"].all()) and (table["passes"] == 2).all()
    assert bool(table.set_index("region").loc["A", "pass1_flagged"])  # contaminated reference in pass 1
    assert table.set_index("region").loc["A", "reference_excluded"] == "C"


def test_greedy_peeling_handles_two_outliers_without_emptying_the_reference():
    df = _data(seed=7, n=3000, drop=0.4)
    rng = np.random.default_rng(9)
    lift = (df["r"] == "A") & (rng.random(len(df)) < 0.35)
    df.loc[lift, "y"] = 1  # A is far more lenient, C far stricter
    table, _ = greedy_peeled_region_test(*_args(df), min_region_cases=20, n_perm=999, seed=7, q=0.05)
    flagged = table.set_index("region")
    assert flagged.loc[["A", "C"], "flagged"].all() and not flagged.loc[["B", "D"], "flagged"].any()
    assert bool(table["converged"].all()) and table["expected_grants"].gt(0).all()


def test_greedy_peeling_with_no_flag_stops_after_one_pass():
    df = _data(seed=11, n=800, drop=0.0)  # no true differences; this draw has no chance flag (smallest q 0.83)
    table, _ = greedy_peeled_region_test(*_args(df), min_region_cases=20, n_perm=499, seed=7, q=0.05)
    assert not table["flagged"].any() and (table["passes"] == 1).all() and bool(table["converged"].all())
    assert (table["reference_excluded"] == "").all()


def test_greedy_peeling_with_no_testable_region_returns_the_empty_frame():
    df = _data(n=40)
    table, insufficient = greedy_peeled_region_test(*_args(df), min_region_cases=500, n_perm=99, seed=7, q=0.05)
    assert table.empty and len(insufficient) == 4 and "converged" in table.columns


def test_strata_with_no_variation_do_not_break_the_draw():
    df = _data(seed=8)
    df.loc[df["s"] == "z | R", "y"] = 1  # a stratum where everyone was granted
    table, _ = fast_region_test(*_args(df), min_region_cases=20, n_perm=199, seed=7, q=0.05)
    assert len(table) == 4 and table["p"].between(0, 1).all()
