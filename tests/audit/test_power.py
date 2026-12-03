import numpy as np

from bail_auditor.audit.config import AuditConfig
from bail_auditor.audit.power import simulate_power

CFG = AuditConfig(power_trials=8, power_n_perm=99, power_drops=(0.05, 0.40))


def _frame(make_audit_frame):
    return make_audit_frame(n_per_region=60, seed=3)


def test_power_reports_main_and_robust_levels_per_region(make_audit_frame):
    res = simulate_power(_frame(make_audit_frame), CFG, 0.65)
    assert res["eligible_regions"] == 4 and res["base_rate"] == 0.65
    assert res["trials"] == 8 and res["n_perm"] == 99
    assert set(res["drops"]) == {"0.05", "0.40"}
    big = res["drops"]["0.40"]
    assert big["main_power"] >= 0.75
    assert big["robust_power"] <= big["main_power"] + 1e-12
    assert big["main_power"] >= res["drops"]["0.05"]["main_power"]
    assert set(big["per_region"]) == {"A", "B", "C", "D"}
    assert all(cell["trials"] == 2 for cell in big["per_region"].values())  # 8 trials cycle over 4 regions
    assert set(res["null"]) == {"any_main_flag_rate", "any_robust_flag_rate"}
    assert 0.0 <= res["null"]["any_robust_flag_rate"] <= res["null"]["any_main_flag_rate"] + 1e-12 <= 1.0 + 1e-12


def test_power_is_deterministic_and_ignores_the_real_outcomes(make_audit_frame):
    df = _frame(make_audit_frame)
    flipped = df.assign(outcome=np.where(df["outcome"] == "bail_granted", "bail_denied", "bail_granted"))
    a = simulate_power(df, CFG, 0.6)
    assert a == simulate_power(df, CFG, 0.6)
    assert a == simulate_power(flipped, CFG, 0.6)  # synthetic outcomes only; real labels never matter


def test_power_is_invariant_to_row_order(make_audit_frame):
    df = _frame(make_audit_frame)
    shuffled = df.sample(frac=1.0, random_state=2).reset_index(drop=True)
    assert simulate_power(df, CFG, 0.6) == simulate_power(shuffled, CFG, 0.6)


def test_no_eligible_region_returns_empty_result(make_audit_frame):
    df = make_audit_frame(n_per_region=10, seed=1)
    res = simulate_power(df, CFG, 0.6)
    assert res["eligible_regions"] == 0 and res["drops"] == {} and res["null"] is None
