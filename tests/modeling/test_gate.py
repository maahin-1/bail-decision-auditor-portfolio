import dataclasses
import math

import pytest

from bail_auditor.modeling.config import Phase2Config
from bail_auditor.modeling.gate import evaluate_gate

CFG = Phase2Config()  # min_macro_f1=0.70, margin 0.08, tfidf shortfall 0.02


def test_gate_passes_when_all_conditions_hold():
    result = evaluate_gate(0.78, 0.79, 0.60, 0.73, CFG)
    assert result.passed is True
    assert result.reasons == []


def test_gate_fails_below_absolute_macro_f1():
    result = evaluate_gate(0.66, 0.80, 0.60, 0.60, CFG)
    assert result.passed is False
    assert any("macro-F1" in r and "required" in r for r in result.reasons)


def test_gate_fails_without_margin_over_majority():
    result = evaluate_gate(0.75, 0.64, 0.60, 0.70, CFG)
    assert result.passed is False
    assert any("majority" in r for r in result.reasons)


def test_gate_fails_when_clearly_worse_than_tfidf():
    result = evaluate_gate(0.71, 0.80, 0.60, 0.80, CFG)
    assert result.passed is False
    assert any("TF-IDF" in r for r in result.reasons)


def test_gate_reports_every_failed_condition():
    result = evaluate_gate(0.50, 0.55, 0.60, 0.80, CFG)
    assert result.passed is False
    assert len(result.reasons) == 3


# --- fail-closed on non-finite inputs ---------------------------------------
_NAN = float("nan")
_GOOD = dict(macro_f1=0.78, accuracy=0.79, majority_accuracy=0.60, tfidf_macro_f1=0.73)


@pytest.mark.parametrize("name", list(_GOOD))
def test_gate_fails_closed_on_nan_in_each_input(name):
    args = {**_GOOD, name: _NAN}
    result = evaluate_gate(cfg=CFG, **args)
    assert result.passed is False
    assert any("not a finite number" in r for r in result.reasons)


def test_gate_fails_closed_on_all_nan():
    assert evaluate_gate(_NAN, _NAN, 0.6, 0.7, CFG).passed is False


@pytest.mark.parametrize("bad", [math.inf, -math.inf])
def test_gate_fails_on_infinite_macro_f1(bad):
    result = evaluate_gate(bad, 0.79, 0.60, 0.73, CFG)
    assert result.passed is False
    assert any("not a finite number" in r for r in result.reasons)


# --- exact boundaries --------------------------------------------------------
def test_macro_f1_boundary_absolute():
    # tfidf low so only the absolute condition is in play
    assert evaluate_gate(CFG.min_macro_f1, 0.9, 0.6, 0.5, CFG).passed is True
    assert evaluate_gate(CFG.min_macro_f1 - 1e-6, 0.9, 0.6, 0.5, CFG).passed is False


def test_accuracy_margin_boundary():
    at = 0.60 + CFG.min_margin_over_majority
    assert evaluate_gate(0.78, at, 0.60, 0.73, CFG).passed is True
    assert evaluate_gate(0.78, at - 1e-6, 0.60, 0.73, CFG).passed is False


def test_tfidf_shortfall_boundary():
    tfidf = 0.90
    at = tfidf - CFG.max_shortfall_vs_tfidf
    assert evaluate_gate(at, 0.9, 0.6, tfidf, CFG).passed is True
    assert evaluate_gate(at - 1e-6, 0.9, 0.6, tfidf, CFG).passed is False


# --- tolerance-pinning tests with float-noise boundaries -------------------
def test_gate_margin_condition_pins_tolerance():
    """Test that tolerance is needed for margin condition with float-noise threshold.

    Float arithmetic: 0.1 + 0.2 = 0.30000000000000004 > 0.3 (literal).
    With tolerance, metric=0.3 passes when threshold_computed=0.30000000000000004.
    Without tolerance, it fails.
    """
    cfg_custom = dataclasses.replace(CFG, min_margin_over_majority=0.2)
    # Set macro_f1 high and tfidf_macro_f1 low to isolate margin condition
    result = evaluate_gate(
        macro_f1=0.78,
        accuracy=0.3,  # literal
        majority_accuracy=0.1,
        tfidf_macro_f1=0.5,  # high enough that tfidf shortfall passes
        cfg=cfg_custom
    )
    assert result.passed is True, f"Should pass with tolerance; reasons: {result.reasons}"

    # Verify that 1e-6 below the threshold fails
    result_below = evaluate_gate(
        macro_f1=0.78,
        accuracy=0.3 - 1e-6,  # well below threshold
        majority_accuracy=0.1,
        tfidf_macro_f1=0.5,
        cfg=cfg_custom
    )
    assert result_below.passed is False


def test_gate_macro_f1_condition_pins_tolerance():
    """Test that tolerance is needed for macro-F1 condition with float-noise threshold.

    Float arithmetic: 0.1 + 0.2 = 0.30000000000000004 > 0.3 (literal).
    With tolerance, macro_f1=0.3 passes when min_macro_f1=0.30000000000000004.
    Without tolerance, it fails.
    """
    cfg_custom = dataclasses.replace(CFG, min_macro_f1=0.1 + 0.2)
    # Set other metrics to pass their conditions
    result = evaluate_gate(
        macro_f1=0.3,  # literal, just below computed threshold
        accuracy=0.9,  # high to pass margin check
        majority_accuracy=0.6,
        tfidf_macro_f1=0.2,  # low to avoid tfidf shortfall
        cfg=cfg_custom
    )
    assert result.passed is True, f"Should pass with tolerance; reasons: {result.reasons}"

    # Verify that 1e-6 below the threshold fails
    result_below = evaluate_gate(
        macro_f1=0.3 - 1e-6,
        accuracy=0.9,
        majority_accuracy=0.6,
        tfidf_macro_f1=0.2,
        cfg=cfg_custom
    )
    assert result_below.passed is False


def test_gate_tfidf_shortfall_condition_pins_tolerance():
    """Test that tolerance is needed for TF-IDF shortfall condition with float-noise.

    Float arithmetic: 0.1 + 0.2 = 0.30000000000000004 > 0.3 (literal).
    With tolerance, macro_f1=0.3 passes when tfidf_macro_f1=0.30000000000000004.
    Without tolerance, it fails (because 0.3 < 0.30000000000000004).
    """
    cfg_custom = dataclasses.replace(
        CFG,
        min_macro_f1=0.1 + 0.2,  # 0.30000000000000004
        max_shortfall_vs_tfidf=0.0  # no shortfall allowed
    )
    # tfidf_macro_f1 uses same 0.1 + 0.2 computation to create float noise
    result = evaluate_gate(
        macro_f1=0.3,  # literal
        accuracy=0.9,  # high to pass margin check
        majority_accuracy=0.6,
        tfidf_macro_f1=0.1 + 0.2,  # 0.30000000000000004, slightly above 0.3
        cfg=cfg_custom
    )
    assert result.passed is True, f"Should pass with tolerance; reasons: {result.reasons}"

    # Verify that 1e-6 below the threshold fails
    result_below = evaluate_gate(
        macro_f1=0.3 - 1e-6,
        accuracy=0.9,
        majority_accuracy=0.6,
        tfidf_macro_f1=0.1 + 0.2,
        cfg=cfg_custom
    )
    assert result_below.passed is False
