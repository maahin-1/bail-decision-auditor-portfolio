"""The fixed model configurations of the protocol, built as scikit-learn pipelines that take raw masked text.

Every learned part (vocabulary, inverse document frequencies, class prior, classifier weights) is created by `fit` on the training part
only; there is no step that sees held-out text before prediction.
"""
import time

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from ..metrics import train_majority_class


class ConstantClassBaseline(ClassifierMixin, BaseEstimator):
    """Predicts, for every input, the most frequent class of the labels it was fitted on (a tie goes to class 0, as
    `modeling.metrics.train_majority_class`). Its probabilities are the training class shares. The class is chosen from training
    labels only: scored on a fold with a different class share, its accuracy can fall below 0.5."""

    def fit(self, X, y):
        y = np.asarray(y)
        self.classes_ = np.array([0, 1])
        self.majority_class_ = int(train_majority_class(y))
        self.class_prior_ = np.array([float((y == 0).mean()), float((y == 1).mean())])
        self.n_features_in_ = 1
        return self

    def predict(self, X):
        return np.full(len(X), self.majority_class_, dtype=int)

    def predict_proba(self, X):
        return np.tile(self.class_prior_, (len(X), 1))


def _vectorizer(spec: dict) -> TfidfVectorizer:
    return TfidfVectorizer(analyzer=spec["analyzer"], ngram_range=tuple(spec["ngram_range"]), min_df=spec["min_df"],
                           sublinear_tf=spec["sublinear_tf"], max_features=spec["max_features"])


def build_pipeline(model: dict) -> Pipeline:
    """Unfitted pipeline for one model entry of the protocol."""
    family = model["family"]
    if family == "constant_train_majority":
        if model.get("params", {}).get("tie_class", 0) != 0:
            raise ValueError("the constant baseline breaks ties toward class 0; the protocol says otherwise")
        return Pipeline([("constant", ConstantClassBaseline())])
    if family == "tfidf_logreg":
        specs = model["vectorizers"]
        if len(specs) == 1:
            features = (f"tfidf_{specs[0]['name']}", _vectorizer(specs[0]))
        else:
            features = ("features", FeatureUnion([(f"tfidf_{s['name']}", _vectorizer(s)) for s in specs]))
        cls = model["classifier"]
        if cls["type"] != "LogisticRegression":
            raise ValueError(f"unsupported classifier {cls['type']!r}")
        clf = LogisticRegression(max_iter=cls["max_iter"], class_weight=cls["class_weight"], random_state=cls["random_state"])
        return Pipeline([features, ("clf", clf)])
    raise ValueError(f"unknown model family {family!r}")


def vectorizers_of(pipeline: Pipeline) -> dict[str, TfidfVectorizer]:
    """The TF-IDF vectorizers of a pipeline by name (empty for the constant baseline)."""
    found = {}
    for name, step in pipeline.steps:
        if isinstance(step, TfidfVectorizer):
            found[name] = step
        elif isinstance(step, FeatureUnion):
            for sub_name, sub in step.transformer_list:
                if isinstance(sub, TfidfVectorizer):
                    found[sub_name] = sub
    return found


class LeakageError(AssertionError):
    """A fitted transformation contains something that could only have come from text outside its training part."""


def assert_fitted_on_training_only(pipeline: Pipeline, train_texts, heldout_texts) -> dict:
    """Prove, for a fitted pipeline, that each vectorizer is exactly what fitting on the training texts alone produces: a clone refitted on
    the training texts has the same vocabulary and the same inverse document frequencies. Also report how many terms appear only in the
    held-out texts (those must be absent from the vocabulary). Raises LeakageError otherwise. The exact refit comparison is what catches a
    fit on held-out text that adds no new term but changes document frequencies (and so IDF and any max_features cut)."""
    report = {}
    for name, vec in vectorizers_of(pipeline).items():
        analyze = vec.build_analyzer()
        train_terms = {t for text in train_texts for t in analyze(text)}
        heldout_only = {t for text in heldout_texts for t in analyze(text)} - train_terms
        vocabulary = set(vec.vocabulary_)
        outside_train = vocabulary - train_terms
        if outside_train:
            raise LeakageError(f"{name}: {len(outside_train)} vocabulary terms do not occur in the training texts")
        present = vocabulary & heldout_only
        if present:  # implied by the check above; kept as an explicit statement of the property
            raise LeakageError(f"{name}: {len(present)} terms found only in held-out texts are in the vocabulary")
        reference = clone(vec).fit(list(train_texts))
        if reference.vocabulary_ != vec.vocabulary_:
            raise LeakageError(f"{name}: the vocabulary differs from a refit on the training texts alone")
        if not np.array_equal(reference.idf_, vec.idf_):
            raise LeakageError(f"{name}: the inverse document frequencies differ from a refit on the training texts alone")
        report[name] = {"vocabulary_size": len(vocabulary), "heldout_only_terms_not_in_vocabulary": len(heldout_only),
                        "vocabulary_terms_outside_training_texts": 0, "identical_to_refit_on_training_texts": True}
    return report


def timed_fit(pipeline: Pipeline, texts, labels) -> float:
    """Fit and return the wall-clock seconds (time.perf_counter). Measured on whatever machine runs it."""
    start = time.perf_counter()
    pipeline.fit(list(texts), np.asarray(labels))
    return time.perf_counter() - start


def timed_predict(pipeline: Pipeline, texts, repeats: int = 3):
    """Labels, P(class 1) and the median wall-clock seconds of `repeats` batch scorings (one `predict_proba` pass over the texts) of the
    same texts. The labels come from a separate, untimed `predict`, so the time is one pass, not two."""
    texts = list(texts)
    seconds, p1 = [], None
    for _ in range(max(1, repeats)):
        start = time.perf_counter()
        proba = pipeline.predict_proba(texts)
        seconds.append(time.perf_counter() - start)
        p1 = proba[:, 1]
    pred = pipeline.predict(texts)
    return np.asarray(pred, dtype=int), np.asarray(p1, dtype=float), float(np.median(seconds))


def describe_pipeline(pipeline: Pipeline) -> dict:
    """The actual parameters of each step and the shape of what was fitted, in plain JSON types."""
    steps = []
    for name, step in pipeline.steps:
        entry = {"name": name, "class": f"{type(step).__module__}.{type(step).__name__}"}
        if isinstance(step, FeatureUnion):
            entry["parts"] = [{"name": n, "class": type(t).__name__, "params": _plain(t.get_params(deep=False)),
                               "vocabulary_size": len(getattr(t, "vocabulary_", {}) or {})} for n, t in step.transformer_list]
        else:
            entry["params"] = _plain(step.get_params(deep=False))
            if isinstance(step, TfidfVectorizer):
                entry["vocabulary_size"] = len(getattr(step, "vocabulary_", {}) or {})
            if isinstance(step, LogisticRegression) and hasattr(step, "coef_"):
                entry["coef_shape"] = list(step.coef_.shape)
                entry["n_iter"] = [int(v) for v in np.ravel(step.n_iter_)]
            if isinstance(step, ConstantClassBaseline) and hasattr(step, "majority_class_"):
                entry["majority_class"] = step.majority_class_
                entry["class_prior"] = [float(v) for v in step.class_prior_]
        steps.append(entry)
    return {"steps": steps}


def _plain(params: dict) -> dict:
    out = {}
    for key, value in params.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            out[key] = value
        elif isinstance(value, (tuple, list)):
            out[key] = [v if isinstance(v, (str, int, float, bool)) or v is None else repr(v) for v in value]
        else:
            out[key] = repr(value)
    return out
