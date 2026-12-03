import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline


def tfidf_baseline_pipeline(seed: int = 0):
    """The word/bigram TF-IDF + class-balanced logistic regression pipeline, unfitted. One definition, so the historical comparison
    and the development benchmark (modeling.devcv) can be checked against each other."""
    return make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, max_features=50000),
        LogisticRegression(max_iter=2000, class_weight="balanced", random_state=seed),
    )


def tfidf_baseline_predict(train_texts, train_labels, test_texts, seed: int = 0) -> np.ndarray:
    """Bag-of-words reference point: a transformer that cannot beat this has not
    earned its cost, and its numbers should not be presented without it."""
    pipeline = tfidf_baseline_pipeline(seed)
    pipeline.fit(list(train_texts), np.asarray(train_labels))
    return pipeline.predict(list(test_texts))
