"""Arm A and its reference points: a bag-of-words classifier with probability calibration."""
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

PRIMARY = "tfidf_lr_platt"


def platt_fit(scores_val, y_val):
    """Return a function mapping raw scores (logits) to Platt-scaled probabilities, fitted on validation only."""
    scores_val = np.asarray(scores_val, dtype=float).reshape(-1, 1)
    model = LogisticRegression(C=1e6, max_iter=1000).fit(scores_val, np.asarray(y_val))
    return lambda scores: model.predict_proba(np.asarray(scores, dtype=float).reshape(-1, 1))[:, 1]


def baseline_arms(train, val, test, seed: int = 7) -> dict:
    """Probabilities for the 200 test cases from each baseline variant (arrays, never written to disk)."""
    pipeline = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, max_features=50000),
        LogisticRegression(max_iter=2000, random_state=seed),
    )
    pipeline.fit(list(train["text"]), train["label"].to_numpy())
    raw_val = pipeline.predict_proba(list(val["text"]))[:, 1]
    raw_test = pipeline.predict_proba(list(test["text"]))[:, 1]
    logit = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))  # noqa: E731
    platt = platt_fit(logit(raw_val), val["label"].to_numpy())
    isotonic = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0).fit(raw_val, val["label"].to_numpy())
    return {
        "constant": np.full(len(test), float(train["label"].mean())),
        "tfidf_lr": raw_test,
        PRIMARY: platt(logit(raw_test)),
        "tfidf_lr_isotonic": isotonic.predict(raw_test),
    }


def recalibrate_on_validation(p_val, y_val, p_test):
    """The same Platt treatment baseline A gets, for a model arm's own probabilities."""
    logit = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))  # noqa: E731
    return platt_fit(logit(np.asarray(p_val, dtype=float)), y_val)(logit(np.asarray(p_test, dtype=float)))
