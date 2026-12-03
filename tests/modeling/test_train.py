import dataclasses

import numpy as np
import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

from bail_auditor.modeling.config import Phase2Config  # noqa: E402
from bail_auditor.modeling.metrics import macro_f1  # noqa: E402
from bail_auditor.modeling.train import predict_logits, train_classifier  # noqa: E402

CFG = Phase2Config(
    max_length=16, batch_size=8, learning_rate=5e-3, warmup_fraction=0.0,
    max_epochs=12, patience=12,
)


def test_predict_logits_returns_one_row_of_two_logits_per_text(
    make_tiny_classifier, tiny_tokenizer, make_separable
):
    texts, _ = make_separable(5)
    logits = predict_logits(make_tiny_classifier(), tiny_tokenizer, texts, 16, 4, "cpu")
    assert logits.shape == (10, 2)


def test_train_classifier_learns_a_separable_task_and_reports_history(
    make_tiny_classifier, tiny_tokenizer, make_separable
):
    train_x, train_y = make_separable(40)
    val_x, val_y = make_separable(10, offset=1000)
    model, info = train_classifier(
        make_tiny_classifier(), tiny_tokenizer, train_x, train_y, val_x, val_y,
        CFG, "cpu", seed=0,
    )
    assert info["best_val_macro_f1"] >= 0.9
    assert 1 <= info["best_epoch"] <= len(info["history"])
    assert set(info["history"][0]) == {"epoch", "train_loss", "val_macro_f1"}
    pred = predict_logits(model, tiny_tokenizer, val_x, 16, 8, "cpu").argmax(axis=1)
    assert macro_f1(val_y, pred) >= 0.9


def test_train_classifier_raises_valueerror_for_zero_max_epochs(
    make_tiny_classifier, tiny_tokenizer, make_separable
):
    train_x, train_y = make_separable(40)
    val_x, val_y = make_separable(10, offset=1000)
    bad_cfg = dataclasses.replace(CFG, max_epochs=0)
    with pytest.raises(ValueError, match="max_epochs"):
        train_classifier(
            make_tiny_classifier(), tiny_tokenizer, train_x, train_y, val_x, val_y,
            bad_cfg, "cpu", seed=0,
        )


def test_train_classifier_raises_runtimeerror_when_no_finite_validation_score(
    make_tiny_classifier, tiny_tokenizer, make_separable, monkeypatch
):
    import bail_auditor.modeling.train

    train_x, train_y = make_separable(40)
    val_x, val_y = make_separable(10, offset=1000)

    # Monkeypatch macro_f1 to always return NaN
    monkeypatch.setattr(
        bail_auditor.modeling.train, "macro_f1", lambda y_true, y_pred: float("nan")
    )

    with pytest.raises(RuntimeError, match="finite validation"):
        train_classifier(
            make_tiny_classifier(), tiny_tokenizer, train_x, train_y, val_x, val_y,
            CFG, "cpu", seed=0,
        )


def test_early_stopping_halts_after_patience_and_reports_best_epoch(
    make_tiny_classifier, tiny_tokenizer, make_separable, monkeypatch
):
    import bail_auditor.modeling.train

    train_x, train_y = make_separable(40)
    val_x, val_y = make_separable(10, offset=1000)
    scores = iter([0.5, 0.9, 0.6, 0.6, 0.6, 0.6])
    classifier = make_tiny_classifier()
    checksums = []

    def fake_macro_f1(y_true, y_pred):
        checksums.append(sum(p.sum().item() for p in classifier.parameters()))
        return next(scores)

    monkeypatch.setattr(bail_auditor.modeling.train, "macro_f1", fake_macro_f1)
    cfg = dataclasses.replace(CFG, max_epochs=6, patience=2)
    model, info = train_classifier(
        classifier, tiny_tokenizer, train_x, train_y, val_x, val_y,
        cfg, "cpu", seed=0,
    )
    assert info["best_epoch"] == 2
    assert info["best_val_macro_f1"] == 0.9
    assert len(info["history"]) == 4  # epoch 2 best, then 2 stale epochs
    # the returned weights are the epoch-2 snapshot, not the final epoch's
    assert info["best_epoch"] < len(info["history"])
    restored = sum(p.sum().item() for p in model.parameters())
    assert len(checksums) == 4
    assert restored == pytest.approx(checksums[1])
    assert restored != pytest.approx(checksums[-1])
