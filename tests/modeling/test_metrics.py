import numpy as np
import pytest

from bail_auditor.modeling.metrics import (
    accuracy,
    bootstrap_ci,
    constant_accuracy,
    macro_f1,
    majority_accuracy,
    summarize,
    train_majority_class,
)


def test_accuracy():
    assert accuracy([1, 1, 0, 0], [1, 0, 0, 0]) == 0.75


def test_macro_f1_known_value():
    # class 1: tp=1 fp=0 fn=1 -> 2/3 ; class 0: tp=2 fp=1 fn=0 -> 4/5
    assert macro_f1([1, 1, 0, 0], [1, 0, 0, 0]) == pytest.approx((2 / 3 + 4 / 5) / 2)


def test_macro_f1_perfect_and_degenerate():
    assert macro_f1([1, 0, 1, 0], [1, 0, 1, 0]) == 1.0
    # predicting only one class scores 0 for the other class
    assert macro_f1([1, 0, 1, 0], [1, 1, 1, 1]) == pytest.approx((2 * 2 / (2 * 2 + 2)) / 2)


def test_majority_accuracy():
    # the HISTORICAL definition (evaluation-prevalence majority), kept so earlier reported numbers stay reproducible
    assert majority_accuracy([1, 1, 1, 0]) == 0.75
    assert majority_accuracy([0, 0, 0, 1]) == 0.75


def test_the_majority_baseline_class_comes_from_training_labels_and_is_scored_as_a_fixed_predictor():
    # train is mostly class 1, test is mostly class 0: the old definition called the baseline 0.75; the fixed predictor scores 0.25
    train, test = [1, 1, 1, 0], [0, 0, 0, 1]
    cls = train_majority_class(train)
    assert cls == 1
    assert constant_accuracy(test, cls) == 0.25
    assert majority_accuracy(test) == 0.75                                    # the old oracle value, unchanged and documented as historical
    assert train_majority_class([0, 0, 0, 1]) == 0 and train_majority_class([0, 1]) == 0       # a tie goes to class 0
    with pytest.raises(ValueError):
        train_majority_class([])
    with pytest.raises(ValueError):
        constant_accuracy([], 0)


def test_summarize_scores_the_fixed_class_pooled_and_per_source_and_has_no_default_class():
    y_true = [0, 0, 0, 1, 1, 0]
    sources = ["a", "a", "a", "a", "b", "b"]
    result = summarize(y_true, [0] * 6, sources, n_boot=20, seed=1, majority_class=1)       # class chosen elsewhere, from training labels
    assert result["pooled"]["majority_accuracy"] == pytest.approx(2 / 6)                    # never max(share, 1 - share)
    assert result["by_source"]["a"]["majority_accuracy"] == pytest.approx(1 / 4)
    assert result["by_source"]["b"]["majority_accuracy"] == pytest.approx(1 / 2)
    with pytest.raises(TypeError):
        summarize(y_true, [0] * 6, sources, n_boot=20, seed=1)                              # omission cannot fall back to the old definition


def test_bootstrap_ci_is_deterministic_and_brackets_the_estimate():
    rng = np.random.default_rng(0)
    y_true = rng.integers(0, 2, 400)
    y_pred = np.where(rng.random(400) < 0.8, y_true, 1 - y_true)
    lo, hi = bootstrap_ci(y_true, y_pred, macro_f1, 200, seed=3)
    assert (lo, hi) == bootstrap_ci(y_true, y_pred, macro_f1, 200, seed=3)
    assert lo < macro_f1(y_true, y_pred) < hi
    assert hi - lo < 0.2


def test_summarize_reports_pooled_and_each_source():
    y_true = [1, 0, 1, 0, 1, 0]
    y_pred = [1, 0, 0, 0, 1, 1]
    sources = ["a", "a", "a", "b", "b", "b"]
    result = summarize(y_true, y_pred, sources, n_boot=50, seed=1, majority_class=1)
    assert result["pooled"]["n"] == 6
    assert set(result["by_source"]) == {"a", "b"}
    assert result["by_source"]["a"]["n"] == 3
    assert set(result["pooled"]) >= {"accuracy", "macro_f1", "macro_f1_ci95", "majority_accuracy"}
