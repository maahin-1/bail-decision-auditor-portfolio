import numpy as np


def accuracy(y_true, y_pred) -> float:
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    return float((y_true == y_pred).mean())


def macro_f1(y_true, y_pred) -> float:
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    scores = []
    for cls in (0, 1):
        tp = int(((y_pred == cls) & (y_true == cls)).sum())
        fp = int(((y_pred == cls) & (y_true != cls)).sum())
        fn = int(((y_pred != cls) & (y_true == cls)).sum())
        denominator = 2 * tp + fp + fn
        scores.append(2 * tp / denominator if denominator else 0.0)
    return float(np.mean(scores))


def train_majority_class(y_train) -> int:
    """The constant class a majority baseline predicts: the most frequent label in the TRAINING labels (a tie goes to 0). It is
    chosen from training data only and then scored, as a fixed predictor, on validation or test data."""
    y = np.asarray(y_train)
    if len(y) == 0:
        raise ValueError("a majority baseline needs training labels")
    return 1 if int((y == 1).sum()) * 2 > len(y) else 0


def constant_accuracy(y_eval, predicted_class: int) -> float:
    """Accuracy of always predicting `predicted_class` on `y_eval`. With the class from `train_majority_class` this is the majority
    baseline: it can be well below 0.5 when the evaluation set's prevalence differs from the training set's."""
    y = np.asarray(y_eval)
    if len(y) == 0:
        raise ValueError("no evaluation labels")
    return float((y == predicted_class).mean())


def majority_accuracy(y_true) -> float:
    """HISTORICAL definition, kept only to reproduce reported numbers: the larger class share of the EVALUATION labels. That is an
    oracle (it looks at the labels being scored, not at training data) and it cannot fall below 0.5. New experiments use
    `train_majority_class` and `constant_accuracy`; earlier results reported with this definition are not edited."""
    share = float(np.mean(np.asarray(y_true)))
    return max(share, 1 - share)


def bootstrap_ci(y_true, y_pred, metric, n_boot: int, seed: int, alpha: float = 0.05):
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    rng = np.random.default_rng(seed)
    n = len(y_true)
    stats = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        stats.append(metric(y_true[idx], y_pred[idx]))
    return float(np.quantile(stats, alpha / 2)), float(np.quantile(stats, 1 - alpha / 2))


def _block(y_true, y_pred, n_boot: int, seed: int, majority_class: int) -> dict:
    if len(y_true) == 0:
        return {"n": 0}
    lo, hi = bootstrap_ci(y_true, y_pred, macro_f1, n_boot, seed)
    return {
        "n": int(len(y_true)),
        "accuracy": accuracy(y_true, y_pred),
        "macro_f1": macro_f1(y_true, y_pred),
        "macro_f1_ci95": [lo, hi],
        "majority_accuracy": constant_accuracy(y_true, majority_class),
    }


def summarize(y_true, y_pred, sources, n_boot: int, seed: int, *, majority_class: int) -> dict:
    """Pooled metrics plus each source dataset separately (TRD §4.2). `majority_class` is required: the constant class chosen from the
    training labels (`train_majority_class`), scored as a fixed predictor on these labels. There is no default, so a caller cannot
    fall back to the evaluation-prevalence definition by omission."""
    y_true, y_pred, sources = np.asarray(y_true), np.asarray(y_pred), np.asarray(sources)
    result = {"pooled": _block(y_true, y_pred, n_boot, seed, majority_class), "by_source": {}}
    for source in sorted(set(sources.tolist())):
        mask = sources == source
        result["by_source"][source] = _block(y_true[mask], y_pred[mask], n_boot, seed, majority_class)
    return result
