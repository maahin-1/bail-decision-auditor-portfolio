"""Development benchmark: per-fold metrics, aggregation across folds, probability metrics and the champion rule. Synthetic values only."""
import numpy as np
import pytest
from sklearn import metrics as skm

from bail_auditor.modeling.devcv.scoring import (aggregate_folds, brier_score, confusion_matrix, fold_metrics, log_loss, per_class, pooled_metrics,
                                                 reliability_table, select_champion, variation)


def sample(seed=0, n=200):
    rng = np.random.default_rng(seed)
    y = (rng.random(n) < 0.6).astype(int)
    p = np.clip(0.55 * y + 0.2 + rng.normal(0, 0.18, n), 0.01, 0.99)
    return y, (p >= 0.5).astype(int), p


def test_per_class_scores_match_scikit_learn():
    y, pred, _ = sample()
    precision, recall, f1, support = skm.precision_recall_fscore_support(y, pred, labels=[0, 1], zero_division=0)
    got = per_class(y, pred)
    for i, name in enumerate(["bail_denied", "bail_granted"]):
        assert got[name]["precision"] == pytest.approx(precision[i]) and got[name]["recall"] == pytest.approx(recall[i])
        assert got[name]["f1"] == pytest.approx(f1[i]) and got[name]["support"] == support[i]
    assert confusion_matrix(y, pred)["matrix"] == skm.confusion_matrix(y, pred, labels=[0, 1]).tolist()


def test_a_class_that_is_never_predicted_has_zero_scores_flagged_as_undefined_not_dropped():
    got = per_class([0, 0, 1, 1], [1, 1, 1, 1])
    assert got["bail_denied"]["precision"] == 0.0 and got["bail_denied"]["undefined"] == ["precision"]
    assert got["bail_denied"]["recall"] == 0.0 and got["bail_granted"]["recall"] == 1.0


def test_probability_metrics_match_scikit_learn_and_reliability_bins_account_for_every_case():
    y, _, p = sample()
    assert brier_score(y, p) == pytest.approx(skm.brier_score_loss(y, p))
    assert log_loss(y, p) == pytest.approx(skm.log_loss(y, p))
    table = reliability_table(y, np.append(p[:-1], 1.0), bins=10)
    assert len(table) == 10 and sum(r["n"] for r in table) == len(y)
    assert table[-1]["n"] >= 1                                                  # a probability of exactly 1.0 lands in the last bin
    assert all(r["mean_predicted"] is None for r in table if r["n"] == 0)


def test_fold_metrics_score_the_constant_class_chosen_from_training_not_the_evaluation_majority():
    y_eval = np.array([0] * 8 + [1] * 2)
    pred = np.zeros(10, dtype=int)
    m = fold_metrics(y_eval, pred, np.full(10, 0.2), train_majority_class=1)
    assert m["constant_baseline_accuracy"] == pytest.approx(0.2)                # an evaluation-majority (oracle) definition would give 0.8
    assert m["accuracy"] == pytest.approx(0.8) and set(m) >= {"macro_f1", "per_class", "confusion", "brier", "log_loss", "reliability"}


def test_aggregation_is_an_equal_weight_mean_of_fold_scores_and_differs_from_pooling_unequal_folds():
    y1, p1 = np.array([1, 1, 1, 0]), np.array([1, 1, 1, 0])                    # perfect fold of 4
    y2, p2 = np.array([1, 0] * 8), np.array([1, 1] * 8)                         # weak fold of 16
    folds = [fold_metrics(y, p, p.astype(float), 1) for y, p in ((y1, p1), (y2, p2))]
    agg = aggregate_folds(folds)
    assert agg["macro_f1"]["mean"] == pytest.approx((folds[0]["macro_f1"] + folds[1]["macro_f1"]) / 2)
    pooled = pooled_metrics(np.concatenate([y1, y2]), np.concatenate([p1, p2]), np.concatenate([p1, p2]).astype(float))
    assert pooled["macro_f1"] != pytest.approx(agg["macro_f1"]["mean"])        # equal-weight mean is not the pooled score
    assert pooled["n"] == 20 and pooled["probability_note"].startswith("uncalibrated")


def test_variation_is_labelled_as_fold_variation_uses_ddof_one_and_reports_no_interval():
    v = variation([0.70, 0.80, 0.90])
    assert v["mean"] == pytest.approx(0.8) and v["sd"] == pytest.approx(0.1) and v["min"] == 0.7 and v["max"] == 0.9
    assert "not a confidence interval" in v["label"]
    assert not any("ci" in key.lower().split("_") or "interval" in key.lower() for key in v if key != "label")
    assert variation([0.5])["sd"] == 0.0


def test_an_undefined_per_class_ratio_is_flagged_in_the_aggregate_not_averaged_in_silently():
    y = np.array([0, 0, 1, 1])
    folds = [fold_metrics(y, np.ones(4, dtype=int), np.full(4, 0.9), 1) for _ in range(3)]    # class 0 is never predicted
    agg = aggregate_folds(folds)["per_class"]["bail_denied"]["precision"]
    assert agg["mean"] == 0.0 and agg["folds_with_undefined_value"] == 3 and "counted as 0.0" in agg["undefined_note"]
    assert "folds_with_undefined_value" not in aggregate_folds(folds)["per_class"]["bail_granted"]["precision"]


def test_aggregate_has_no_confidence_interval_fields_anywhere():
    y, pred, p = sample()
    agg = aggregate_folds([fold_metrics(y, pred, p, 1)] * 3)
    flat = str(agg)
    assert "ci95" not in flat and "bootstrap" not in flat.lower()


# ---- champion rule -------------------------------------------------------------------------------------------------------------

def cands(a, b, c, ll=(0.69, 0.6, 0.55)):
    return {"A": {"mean_macro_f1": a, "mean_log_loss": ll[0], "complexity_rank": 0},
            "B": {"mean_macro_f1": b, "mean_log_loss": ll[1], "complexity_rank": 1},
            "C": {"mean_macro_f1": c, "mean_log_loss": ll[2], "complexity_rank": 2}}


def test_the_highest_mean_macro_f1_wins_when_it_is_clear():
    s = select_champion(cands(0.38, 0.75, 0.80), tie_tolerance=0.005)
    assert s["champion"] == "C" and s["tied_with_best"] == ["C"] and s["provisional"] is True and "development estimate" in s["caveat"]


def test_models_within_the_tolerance_tie_and_the_simpler_one_wins():
    s = select_champion(cands(0.38, 0.760, 0.764), tie_tolerance=0.005)
    assert s["champion"] == "B" and s["tied_with_best"] == ["B", "C"] and s["highest_scoring"] == "C"
    assert "lowest complexity rank" in s["reason"]


def test_the_tolerance_boundary_is_inclusive_and_just_outside_it_does_not_tie():
    assert select_champion(cands(0.0, 0.750, 0.755), 0.005)["champion"] == "B"
    assert select_champion(cands(0.0, 0.750, 0.756), 0.005)["champion"] == "C"


def test_a_constant_or_lexical_baseline_can_be_the_champion():
    assert select_champion(cands(0.90, 0.5, 0.4), 0.005)["champion"] == "A"
    assert select_champion(cands(0.1, 0.8, 0.78), 0.005)["champion"] == "B"


def test_with_equal_complexity_rank_the_lower_log_loss_breaks_the_tie_and_a_missing_set_is_an_error():
    tied = {"X": {"mean_macro_f1": 0.7, "mean_log_loss": 0.6, "complexity_rank": 1}, "Y": {"mean_macro_f1": 0.7, "mean_log_loss": 0.5, "complexity_rank": 1}}
    assert select_champion(tied, 0.005)["champion"] == "Y"
    with pytest.raises(ValueError):
        select_champion({}, 0.005)
