import numpy as np
import pandas as pd

from bail_auditor.audit.region_test import benjamini_hochberg, peeled_region_test, stratified_region_test


def _data(seed=1, n=800, drop_region=None, drop=0.0):
    rng = np.random.default_rng(seed)
    ids = np.array([f"c{i:05d}" for i in range(n)])
    strata = rng.integers(0, 12, n)
    regions = rng.choice(list("ABCDEFGH"), n)
    p = np.where(regions == drop_region, 0.65 - drop, 0.65)
    return ids, (rng.random(n) < p).astype(int), strata, regions


def test_bh_known_vector():
    adj, flagged = benjamini_hochberg([0.01, 0.04, 0.03, 0.005], 0.05)
    assert np.allclose(adj, [0.02, 0.04, 0.04, 0.02])
    assert flagged.all()
    adj, flagged = benjamini_hochberg([0.2, 0.5, 0.9], 0.05)
    assert not flagged.any() and np.allclose(adj, [0.6, 0.75, 0.9])


def test_bh_is_monotone_and_handles_empty():
    adj, flagged = benjamini_hochberg([], 0.05)
    assert adj.size == 0 and flagged.size == 0
    p = np.array([0.001, 0.02, 0.2, 0.04, 0.5])
    adj, _ = benjamini_hochberg(p, 0.05)
    order = np.argsort(p)
    assert (np.diff(adj[order]) >= -1e-12).all()


def test_expected_grants_use_the_other_regions_rate_in_the_same_stratum():
    # one stratum; region X: 4 cases all granted; region Y: 6 cases, 2 granted.
    # X is compared with Y only (rate 2/6): expected = 4 * 2/6, deviation = 4 - 4/3.
    ids = np.array([f"c{i}" for i in range(10)])
    y = np.array([1, 1, 1, 1, 1, 1, 0, 0, 0, 0])
    regions = np.array(["X"] * 4 + ["Y"] * 6)
    out, insufficient = stratified_region_test(ids, y, np.zeros(10), regions, 4, 99, 7, 0.05)
    x = out.set_index("region").loc["X"]
    assert x["n"] == 4 and x["observed_grants"] == 4
    assert abs(x["expected_grants"] - 4 / 3) < 1e-9
    assert abs(x["diff_pp"] - 100 * (4 - 4 / 3) / 4) < 1e-9 and x["direction"] == "more lenient"
    assert not insufficient and set(out["region"]) == {"X", "Y"}


def test_excluded_regions_do_not_enter_other_regions_reference():
    ids = np.array([f"c{i}" for i in range(12)])
    y = np.array([1, 1, 1, 1, 0, 0, 0, 0, 1, 1, 0, 0])  # X all granted, Y all denied, Z half
    regions = np.array(["X"] * 4 + ["Y"] * 4 + ["Z"] * 4)
    base, _ = stratified_region_test(ids, y, np.zeros(12), regions, 4, 49, 7, 0.05)
    peeled, _ = stratified_region_test(ids, y, np.zeros(12), regions, 4, 49, 7, 0.05,
                                       exclude_from_reference=("Y",))
    assert abs(base.set_index("region").loc["Z", "expected_rate"] - 0.5) < 1e-9   # X and Y average
    assert abs(peeled.set_index("region").loc["Z", "expected_rate"] - 1.0) < 1e-9  # only X remains
    # the excluded region itself is still tested, against the non-excluded others
    assert abs(peeled.set_index("region").loc["Y", "expected_rate"] - 0.75) < 1e-9


def test_regions_below_the_minimum_are_listed_not_tested():
    ids, y, strata, regions = _data()
    regions = regions.astype(object).copy()
    regions[:5] = "TINY"
    out, insufficient = stratified_region_test(ids, y, strata, regions, 20, 99, 7, 0.05)
    assert "TINY" in insufficient and "TINY" not in set(out["region"])


def test_planted_regional_drop_is_flagged_as_stricter():
    ids, y, strata, regions = _data(drop_region="C", drop=0.35)
    out, _ = peeled_region_test(ids, y, strata, regions, 20, 999, 7, 0.05)
    row = out.set_index("region").loc["C"]
    assert bool(row["flagged"]) and row["direction"] == "stricter" and row["diff_pp"] < -15


def test_pure_noise_rarely_flags_anything():
    flags = 0
    for seed in range(60):
        ids, y, strata, regions = _data(seed=100 + seed, n=600)
        out, _ = peeled_region_test(ids, y, strata, regions, 20, 199, seed, 0.05)
        flags += bool(out["flagged"].any())
    assert flags <= 8  # nominal rate 5%; fixed seeds make this deterministic


def test_deterministic_and_row_order_invariant():
    ids, y, strata, regions = _data(drop_region="C", drop=0.3)
    a, _ = peeled_region_test(ids, y, strata, regions, 20, 299, 7, 0.05)
    b, _ = peeled_region_test(ids, y, strata, regions, 20, 299, 7, 0.05)
    assert a.equals(b)
    perm = np.random.default_rng(0).permutation(len(ids))
    c, _ = peeled_region_test(ids[perm], y[perm], strata[perm], regions[perm], 20, 299, 7, 0.05)
    assert np.allclose(a["p"].to_numpy(), c["p"].to_numpy())
    assert a["region"].tolist() == c["region"].tolist()


def test_no_testable_region_returns_empty_frame_with_columns():
    ids, y, strata, regions = _data(n=50)
    out, insufficient = stratified_region_test(ids, y, strata, regions, 1000, 99, 7, 0.05)
    assert out.empty and "flagged" in out.columns and insufficient


def test_one_extreme_region_does_not_make_the_others_look_deviant():
    # Region C is planted very strict. Against a pooled reference the other regions look
    # "more lenient"; the peeled test must flag only C and compare the rest with each other.
    rng = np.random.default_rng(3)
    n = 360
    ids = np.array([f"c{i:05d}" for i in range(n)])
    regions = np.array(["A", "B", "C", "D"])[np.arange(n) % 4].astype(object)
    strata = (np.arange(n) // 4) % 3
    y = (rng.random(n) < np.where(regions == "C", 0.2, 0.65)).astype(int)
    out, _ = peeled_region_test(ids, y, strata, regions, 20, 499, 7, 0.05)
    row = out.set_index("region")
    assert bool(row.loc["C", "flagged"]) and row.loc["C", "direction"] == "stricter"
    assert not row.loc[["A", "B", "D"], "flagged"].any()
    assert (row.loc[["A", "B", "D"], "reference_excluded"] == "C").all()
    assert row["passes"].iloc[0] >= 2 and row["converged"].all()
    assert abs(row.loc[["A", "B", "D"], "expected_rate"].mean() - 0.65) < 0.08


def test_peeled_test_without_any_flag_is_a_single_pass():
    # Every stratum holds one case per region, all with the same outcome: no region can deviate.
    n = 400
    ids = np.array([f"c{i:05d}" for i in range(n)])
    regions = np.array(list("ABCD"), dtype=object)[np.arange(n) % 4]
    strata = np.arange(n) // 4
    y = (strata % 2).astype(int)
    out, _ = peeled_region_test(ids, y, strata, regions, 20, 199, 7, 0.05)
    assert not out["flagged"].any()
    assert (out["passes"] == 1).all() and (out["reference_excluded"] == "").all()
    assert out["converged"].all() and (out["direction"] == "none").all()
    assert np.allclose(out["diff_pp"], 0.0)


def test_oscillating_peeling_is_reported_as_not_converged_with_the_exclusion_actually_used(monkeypatch):
    from bail_auditor.audit import region_test as rt

    def table(flagged):
        return pd.DataFrame({"region": list("ABC"), "flagged": [r in flagged for r in "ABC"],
                             "direction": "stricter", "p": 0.5, "q": 0.5})

    def fake(case_ids, outcome, strata, regions, min_region_cases, n_perm, seed, q, exclude_from_reference=()):
        # pass 1 flags A and B; once both are excluded nothing is flagged any more
        return (table({"A", "B"}) if not exclude_from_reference else table(set())), []

    monkeypatch.setattr(rt, "stratified_region_test", fake)
    out, _ = rt.peeled_region_test(None, None, None, None, 1, 1, 1, 0.05)
    assert not out["converged"].any() and (out["passes"] == 2).all()
    assert not out["flagged"].any()  # the final computed pass flagged nothing...
    assert out.set_index("region")["reference_excluded"].to_dict() == {"A": "B", "B": "A", "C": "A;B"}  # ...with A,B excluded
    assert out["pass1_flagged"].tolist() == [True, True, False]
