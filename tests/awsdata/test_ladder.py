import numpy as np
import pandas as pd

from bail_auditor.awsdata.ladder import run_ladder, split_frame


def _frame(n=1200, signal=True, seed=0):
    rng = np.random.default_rng(seed)
    court = rng.choice(["A", "B"], n)
    label = (rng.random(n) < np.where(court == "A", 0.85, 0.55)).astype(int)
    words = rng.choice(["alpha", "beta", "gamma", "delta", "kappa", "sigma"], (n, 6))
    head = []
    for i in range(n):
        extra = (["strong", "bond"] if label[i] else ["weak", "danger"]) if signal else []
        head.append(" ".join(list(words[i]) + extra + [f"unique{i}"]))
    return pd.DataFrame({
        "court": court, "bail_type": "regular", "year": 2022, "crime_category": "Murder",
        "label": label, "head": head, "tail": ["x " + h for h in head],
    })


def test_split_is_grouped_by_identical_head_text_and_reproducible():
    df = _frame(400)
    df.loc[10:19, "head"] = "same text"
    a, b = split_frame(df, seed=7), split_frame(df, seed=7)
    assert a.equals(b) and set(a) == {"train", "val", "test"}
    assert a.loc[10:19].nunique() == 1


def test_text_that_carries_signal_beats_the_structured_baseline():
    out = run_ladder(_frame(signal=True), n_boot=200, seed=7)
    assert out["models"]["C_text_plus_structured"]["macro_f1"] > out["models"]["B_structured"]["macro_f1"] + 0.1
    assert out["c_minus_b"]["macro_f1"]["ci_low"] > 0
    assert out["c_minus_b"]["brier"]["ci_high"] < 0          # lower Brier is better, so the difference is negative
    assert out["numerical_gate"] is True
    assert out["data_validity_gate"] is None and out["claim_allowed"] is False      # a numerical pass is not approval
    assert "bar_met" not in out


def test_noise_text_does_not_meet_the_bar_and_court_alone_is_the_floor():
    out = run_ladder(_frame(signal=False), n_boot=200, seed=7)
    assert out["numerical_gate"] is False and out["claim_allowed"] is False
    a, b = out["models"]["A_court_only"], out["models"]["B_structured"]
    assert abs(a["brier"] - b["brier"]) < 0.01


def test_output_has_only_aggregates_and_terms_not_texts():
    out = run_ladder(_frame(), n_boot=50, seed=7)
    assert set(out["models"]) == {"A_court_only", "B_structured", "C_text_plus_structured", "T_tail_control"}
    assert all(isinstance(t, str) for t in out["top_terms"]["granted"] + out["top_terms"]["denied"])
    assert "head" not in out and "tail" not in out
