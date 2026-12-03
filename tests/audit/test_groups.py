import numpy as np
import pandas as pd

from bail_auditor.audit.config import AuditConfig
from bail_auditor.audit.groups import group_overview, history_groups, main_groups, tier_groups


def _df():
    return pd.DataFrame({
        "crime_type": ["Murder", "Murder", "Fraud or Cheating"],
        "bail_type": ["Regular", "Anticipatory", "Regular"],
        "offense_sections": ["302;34", "", "420"],
        "prior_cases": ["Yes", None, "no"],
    })


def test_main_groups():
    assert main_groups(_df()).tolist() == [
        "Murder | Regular", "Murder | Anticipatory", "Fraud or Cheating | Regular"]


def test_tier_groups_none_when_tier_unknown():
    assert tier_groups(_df()).tolist() == ["life_or_death | Regular", None, "3_to_7y | Regular"]


def test_history_groups_normalises_prior_cases():
    assert history_groups(_df()).tolist() == [
        "Murder | Regular | prior:Yes", "Murder | Anticipatory | prior:Unknown",
        "Fraud or Cheating | Regular | prior:No"]


def test_group_functions_never_need_the_outcome_column():
    df = _df()
    with_outcome = df.assign(outcome=["bail_granted", "bail_denied", "bail_granted"])
    for fn in (main_groups, tier_groups, history_groups):
        assert fn(df).tolist() == fn(with_outcome).tolist()


def test_group_overview_reports_rates_and_insufficient_data():
    df = pd.DataFrame({"outcome_bin": [1, 1, 0, 1, 0, 1, 1], "region": list("AABBCCC")})
    groups = pd.Series(["big"] * 5 + ["small"] * 2)
    out = group_overview(df, groups, AuditConfig()).set_index("group")
    assert out.loc["big", "n"] == 5 and out.loc["big", "grants"] == 3
    assert out.loc["big", "denials"] == 2 and out.loc["big", "status"] == "ok"
    assert abs(out.loc["big", "grant_rate"] - 0.6) < 1e-12
    assert out.loc["big", "regions"] == 3
    assert out.loc["small", "status"] == "insufficient data"
    assert np.isnan(out.loc["small", "grant_rate"])
