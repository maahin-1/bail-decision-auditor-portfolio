"""Metrics for one held-out fold, their aggregation across folds and over the combined out-of-fold predictions, and the champion rule.

Class 0 is bail_denied and class 1 is bail_granted. Fold-to-fold spread is reported as variation (min, max, standard deviation with
ddof=1); it is not an interval, and nothing here produces a confidence interval.
"""
import numpy as np

from ..metrics import accuracy, constant_accuracy, macro_f1

CLASS_NAMES = {0: "bail_denied", 1: "bail_granted"}
EPS = 1e-15


def confusion_matrix(y_true, y_pred) -> dict:
    """Rows are the source label, columns the prediction: [[true 0 -> pred 0, true 0 -> pred 1], [true 1 -> pred 0, true 1 -> pred 1]]."""
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    matrix = [[int(((y_true == t) & (y_pred == p)).sum()) for p in (0, 1)] for t in (0, 1)]
    return {"labels": ["bail_denied", "bail_granted"], "rows": "source label", "columns": "prediction", "matrix": matrix}


def per_class(y_true, y_pred) -> dict:
    """Precision, recall, F1 and support per class. A ratio with an empty denominator is 0.0 and flagged in `undefined`."""
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    out = {}
    for cls, name in CLASS_NAMES.items():
        tp = int(((y_pred == cls) & (y_true == cls)).sum())
        fp = int(((y_pred == cls) & (y_true != cls)).sum())
        fn = int(((y_pred != cls) & (y_true == cls)).sum())
        undefined = []
        if tp + fp == 0:
            undefined.append("precision")
        if tp + fn == 0:
            undefined.append("recall")
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0
        out[name] = {"precision": float(precision), "recall": float(recall), "f1": float(f1), "support": tp + fn,
                     "predicted": tp + fp, "undefined": undefined}
    return out


def brier_score(y_true, p1) -> float:
    y_true, p1 = np.asarray(y_true, dtype=float), np.asarray(p1, dtype=float)
    return float(np.mean((p1 - y_true) ** 2))


def log_loss(y_true, p1) -> float:
    y_true, p1 = np.asarray(y_true, dtype=float), np.clip(np.asarray(p1, dtype=float), EPS, 1 - EPS)
    return float(-np.mean(y_true * np.log(p1) + (1 - y_true) * np.log(1 - p1)))


def reliability_table(y_true, p1, bins: int = 10) -> list[dict]:
    """Equal-width bins of P(bail_granted): count, mean predicted probability and observed share of granted per bin. Empty bins are
    kept with n=0. These probabilities are not calibrated; the table shows how far from calibrated they are."""
    y_true, p1 = np.asarray(y_true, dtype=float), np.asarray(p1, dtype=float)
    edges = np.linspace(0.0, 1.0, bins + 1)
    index = np.minimum(np.digitize(p1, edges[1:-1], right=False), bins - 1)
    rows = []
    for b in range(bins):
        mask = index == b
        n = int(mask.sum())
        rows.append({"bin": b, "lo": float(edges[b]), "hi": float(edges[b + 1]), "n": n,
                     "mean_predicted": float(p1[mask].mean()) if n else None,
                     "observed_granted_share": float(y_true[mask].mean()) if n else None})
    return rows


def fold_metrics(y_true, y_pred, p1, train_majority_class: int, bins: int = 10) -> dict:
    """Metrics on one held-out fold. `train_majority_class` is the constant class chosen from that fold's TRAINING labels."""
    return {
        "n": int(len(np.asarray(y_true))),
        "accuracy": accuracy(y_true, y_pred),
        "macro_f1": macro_f1(y_true, y_pred),
        "per_class": per_class(y_true, y_pred),
        "confusion": confusion_matrix(y_true, y_pred),
        "constant_baseline_accuracy": constant_accuracy(y_true, train_majority_class),
        "brier": brier_score(y_true, p1),
        "log_loss": log_loss(y_true, p1),
        "reliability": reliability_table(y_true, p1, bins),
    }


def variation(values) -> dict:
    """Mean and spread of a per-fold quantity. `sd` uses ddof=1. This is variation across folds, not a confidence interval."""
    v = np.asarray(values, dtype=float)
    return {"mean": float(v.mean()), "min": float(v.min()), "max": float(v.max()),
            "sd": float(v.std(ddof=1)) if len(v) > 1 else 0.0, "n_folds": int(len(v)),
            "label": "fold-to-fold variation; not a confidence interval"}


def aggregate_folds(per_fold: list[dict]) -> dict:
    """Equal-weight aggregation over the folds of the per-fold metrics."""
    out = {"macro_f1": variation([f["macro_f1"] for f in per_fold]),
           "accuracy": variation([f["accuracy"] for f in per_fold]),
           "constant_baseline_accuracy": variation([f["constant_baseline_accuracy"] for f in per_fold]),
           "brier": variation([f["brier"] for f in per_fold]),
           "log_loss": variation([f["log_loss"] for f in per_fold]),
           "per_class": {}}
    for name in CLASS_NAMES.values():
        out["per_class"][name] = {}
        for k in ("precision", "recall", "f1"):
            entry = variation([f["per_class"][name][k] for f in per_fold])
            undefined = sum(k in f["per_class"][name]["undefined"] for f in per_fold)
            if undefined:
                entry["folds_with_undefined_value"] = undefined
                entry["undefined_note"] = "folds where the ratio had an empty denominator are counted as 0.0 in this mean and spread"
            out["per_class"][name][k] = entry
    return out


def pooled_metrics(y_true, y_pred, p1, bins: int = 10) -> dict:
    """Metrics on the combined out-of-fold predictions (every case held out once). Pooling mixes folds whose models differ; it is a
    descriptive summary, and its macro-F1 is not the selection metric."""
    return {"n": int(len(np.asarray(y_true))), "accuracy": accuracy(y_true, y_pred), "macro_f1": macro_f1(y_true, y_pred),
            "per_class": per_class(y_true, y_pred), "confusion": confusion_matrix(y_true, y_pred),
            "brier": brier_score(y_true, p1), "log_loss": log_loss(y_true, p1), "reliability": reliability_table(y_true, p1, bins),
            "probability_note": "uncalibrated: no calibration was fitted"}


def select_champion(candidates: dict[str, dict], tie_tolerance: float) -> dict:
    """Apply the protocol's rule. `candidates` maps model id to {"mean_macro_f1", "mean_log_loss", "complexity_rank"}.
    Models within `tie_tolerance` of the best mean macro-F1 are tied; the champion is the lowest complexity_rank among them, then the
    lowest mean log loss, then the id."""
    if not candidates:
        raise ValueError("no candidates")
    best = max(c["mean_macro_f1"] for c in candidates.values())
    tied = sorted(m for m, c in candidates.items() if best - c["mean_macro_f1"] <= tie_tolerance + 1e-12)
    champion = min(tied, key=lambda m: (candidates[m]["complexity_rank"], candidates[m]["mean_log_loss"], m))
    top = max(candidates, key=lambda m: (candidates[m]["mean_macro_f1"], -candidates[m]["complexity_rank"]))
    if champion == top:
        reason = (f"{champion} has the highest mean per-fold macro-F1 ({candidates[champion]['mean_macro_f1']:.4f})"
                  + (f"; {len(tied) - 1} other model(s) were within the {tie_tolerance} tie tolerance and it has the lowest complexity "
                     "rank among the tied" if len(tied) > 1 else ""))
    else:
        reason = (f"{top} has the highest mean per-fold macro-F1 ({candidates[top]['mean_macro_f1']:.4f}), but {len(tied)} models are "
                  f"within the {tie_tolerance} tie tolerance of it; {champion} has the lowest complexity rank among them")
    return {"champion": champion, "provisional": True, "best_mean_macro_f1": float(best), "tie_tolerance": float(tie_tolerance),
            "tied_with_best": tied, "highest_scoring": top,
            "ranking": sorted(({"model": m, **c} for m, c in candidates.items()), key=lambda r: -r["mean_macro_f1"]),
            "reason": reason,
            "caveat": "selection and evaluation use the same folds; the champion's score is a development estimate and is optimistic to "
                      "an unknown degree"}
