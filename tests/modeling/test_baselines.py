import numpy as np

from bail_auditor.modeling.baselines import tfidf_baseline_predict


def test_tfidf_baseline_learns_a_separable_vocabulary():
    pos = [f"custody release weak evidence case{i % 5}" for i in range(30)]
    neg = [f"flight risk strong evidence case{i % 5}" for i in range(30)]
    train_texts = pos + neg
    train_labels = [1] * 30 + [0] * 30
    pred = tfidf_baseline_predict(
        train_texts, train_labels, ["custody release weak", "flight risk strong"]
    )
    assert np.array_equal(pred, [1, 0])
