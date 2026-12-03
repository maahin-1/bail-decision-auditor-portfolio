"""Development benchmark: fixed model builders, the training-derived constant baseline and train-only fitting. Synthetic fixtures only."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from bail_auditor.modeling.baselines import tfidf_baseline_pipeline
from bail_auditor.modeling.devcv.data import admit_frame
from bail_auditor.modeling.devcv.folds import make_folds
from bail_auditor.modeling.devcv.models import (ConstantClassBaseline, LeakageError, assert_fitted_on_training_only, build_pipeline,
                                                 describe_pipeline, timed_fit, timed_predict, vectorizers_of)
from bail_auditor.modeling.devcv.protocol import load_protocol
from bail_auditor.modeling.metrics import constant_accuracy, train_majority_class
from frames import build_target_status_table

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = load_protocol(ROOT / "experiments" / "dev_cv_bail1200_v1" / "protocol.json")
MODELS = {m["id"]: m for m in PROTOCOL["models"]}
TRAIN = ["custody was long and no antecedents", "no antecedents recorded here", "flight risk and repeat offender", "repeat offender noted here",
         "custody was long again", "flight risk shown again"]
LABELS = [1, 1, 0, 0, 1, 0]
HELD = ["completely unseen zzqxunique wording about custody", "another zzqxunique case with flight risk"]


# ---- the training-derived constant baseline -------------------------------------------------------------------------------------

def test_the_constant_baseline_takes_its_class_from_training_labels_and_scores_below_half_on_a_reversed_evaluation_fold():
    pipe = build_pipeline(MODELS["A_constant_train_majority"])
    train_labels = np.array([1] * 8 + [0] * 2)
    pipe.fit(["t"] * 10, train_labels)
    eval_labels = np.array([0] * 8 + [1] * 2)                                # prevalence reversed on the evaluation side
    pred = pipe.predict(["e"] * 10)
    assert set(pred) == {1} and train_majority_class(train_labels) == 1
    assert float((pred == eval_labels).mean()) == constant_accuracy(eval_labels, 1) == pytest.approx(0.2)   # an oracle would say 0.8
    assert pipe.predict_proba(["e"])[0].tolist() == [0.2, 0.8]               # training class shares, not evaluation shares


def test_the_constant_baseline_is_refitted_in_every_fold_from_that_folds_training_part():
    frame, _, _ = admit_frame(build_target_status_table(n_bail=100, n_ildc=0), PROTOCOL)
    folds = make_folds(frame, 5, 2026)
    fitted = []                                  # keep every fitted object alive: ids of freed objects can be reused, which would make a set of ids undercount
    for k in range(5):
        held = set(folds.loc[folds["fold"] == k, "case_id"])
        train = frame[~frame["case_id"].isin(held)]
        pipe = build_pipeline(MODELS["A_constant_train_majority"])
        pipe.fit(list(train["text"]), train["label"])
        assert pipe.steps[0][1].majority_class_ == train_majority_class(train["label"])
        assert pipe.steps[0][1].class_prior_[1] == pytest.approx(train["label"].mean())
        fitted.append(pipe.steps[0][1])
    assert len({id(f) for f in fitted}) == 5                                  # a new fitted object per fold, nothing shared


def test_a_tie_in_the_training_labels_goes_to_class_zero_and_probabilities_cover_both_classes():
    pipe = build_pipeline(MODELS["A_constant_train_majority"]).fit(["a", "b"], [1, 0])
    assert pipe.predict(["x", "y"]).tolist() == [0, 0] and pipe.predict_proba(["x"]).shape == (1, 2)
    one_class = build_pipeline(MODELS["A_constant_train_majority"]).fit(["a", "b"], [1, 1])
    assert one_class.predict_proba(["x"])[0].tolist() == [0.0, 1.0]


def test_the_constant_baseline_carries_no_text_transformation():
    pipe = build_pipeline(MODELS["A_constant_train_majority"])
    assert vectorizers_of(pipe) == {} and [n for n, _ in pipe.steps] == ["constant"]
    assert isinstance(pipe.steps[0][1], ConstantClassBaseline)


# ---- train-only preprocessing ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("model_id", ["B_word_tfidf_lr", "C_char_word_lr"])
def test_vocabulary_and_idf_come_from_the_training_part_only(model_id):
    pipe = build_pipeline(MODELS[model_id])
    pipe.fit(TRAIN, LABELS)
    report = assert_fitted_on_training_only(pipe, TRAIN, HELD)
    for name, vec in vectorizers_of(pipe).items():
        assert report[name]["heldout_only_terms_not_in_vocabulary"] > 0          # the check had something to catch
        assert "zzqxunique" not in vec.vocabulary_ and not any("zzqx" in term for term in vec.vocabulary_)


def test_the_train_only_check_can_actually_detect_a_vectorizer_fitted_on_held_out_text():
    leaky = build_pipeline(MODELS["B_word_tfidf_lr"])
    leaky.fit(TRAIN + HELD, LABELS + [1, 0])                                   # the mistake the protocol forbids
    with pytest.raises(LeakageError, match="do not occur in the training texts"):
        assert_fitted_on_training_only(leaky, TRAIN, HELD)


@pytest.mark.parametrize("model_id", ["B_word_tfidf_lr", "C_char_word_lr"])
def test_a_fit_on_held_out_text_that_adds_no_new_term_is_still_caught_through_the_idf(model_id):
    seen_terms_only = ["custody was long", "flight risk shown again", "no antecedents recorded here"]   # every term already occurs in TRAIN
    leaky = build_pipeline(MODELS[model_id]).fit(TRAIN + seen_terms_only * 2, LABELS + [1, 0, 1] * 2)
    with pytest.raises(LeakageError, match="differ from a refit on the training texts alone|differs from a refit"):
        assert_fitted_on_training_only(leaky, TRAIN, seen_terms_only)


def test_the_proof_records_that_each_vectorizer_equals_a_refit_on_the_training_texts():
    pipe = build_pipeline(MODELS["C_char_word_lr"]).fit(TRAIN, LABELS)
    report = assert_fitted_on_training_only(pipe, TRAIN, HELD)
    assert all(r["identical_to_refit_on_training_texts"] for r in report.values())


def test_idf_of_a_shared_term_changes_when_held_out_text_is_added_to_the_fit():
    honest = build_pipeline(MODELS["B_word_tfidf_lr"]).fit(TRAIN, LABELS)
    leaky = build_pipeline(MODELS["B_word_tfidf_lr"]).fit(TRAIN + HELD * 3, LABELS + [1, 0] * 3)
    term = "custody"
    idf_honest = vectorizers_of(honest)["tfidf_word"].idf_[vectorizers_of(honest)["tfidf_word"].vocabulary_[term]]
    idf_leaky = vectorizers_of(leaky)["tfidf_word"].idf_[vectorizers_of(leaky)["tfidf_word"].vocabulary_[term]]
    assert idf_honest != pytest.approx(idf_leaky)                              # so a fit on held-out text would be visible in the weights


def test_timed_predict_times_one_scoring_pass_and_returns_labels_consistent_with_the_probabilities():
    pipe = build_pipeline(MODELS["B_word_tfidf_lr"]).fit(TRAIN, LABELS)
    pred, p1, seconds = timed_predict(pipe, TRAIN, repeats=2)
    assert seconds >= 0 and (pred == (p1 > 0.5).astype(int)).all()


def test_prediction_does_not_refit_the_vectorizers():
    pipe = build_pipeline(MODELS["C_char_word_lr"]).fit(TRAIN, LABELS)
    before = {n: (len(v.vocabulary_), v.idf_.copy()) for n, v in vectorizers_of(pipe).items()}
    pred, p1, seconds = timed_predict(pipe, HELD)
    after = {n: (len(v.vocabulary_), v.idf_) for n, v in vectorizers_of(pipe).items()}
    assert all(before[n][0] == after[n][0] and np.array_equal(before[n][1], after[n][1]) for n in before)
    assert len(pred) == len(p1) == 2 and seconds >= 0


# ---- configuration fidelity -----------------------------------------------------------------------------------------------------

def test_model_b_is_the_existing_word_bigram_baseline_with_the_same_parameters():
    ours = build_pipeline(MODELS["B_word_tfidf_lr"])
    existing = tfidf_baseline_pipeline(seed=PROTOCOL["models"][1]["classifier"]["random_state"])
    for (_, a), (_, b) in zip(ours.steps, existing.steps):
        assert type(a) is type(b) and a.get_params() == b.get_params()


def test_model_c_adds_a_character_block_to_the_same_word_block_and_classifier():
    c, b = build_pipeline(MODELS["C_char_word_lr"]), build_pipeline(MODELS["B_word_tfidf_lr"])
    assert set(vectorizers_of(c)) == {"tfidf_word", "tfidf_char"}
    assert vectorizers_of(c)["tfidf_word"].get_params() == vectorizers_of(b)["tfidf_word"].get_params()
    assert vectorizers_of(c)["tfidf_char"].analyzer == "char_wb" and vectorizers_of(c)["tfidf_char"].ngram_range == (2, 5)
    assert c.steps[-1][1].get_params() == b.steps[-1][1].get_params()


def test_the_fitted_parameters_are_described_in_plain_json_types():
    import json
    pipe = build_pipeline(MODELS["C_char_word_lr"]).fit(TRAIN, LABELS)
    text = json.dumps(describe_pipeline(pipe))
    assert "LogisticRegression" in text and "vocabulary_size" in text and "class_weight" in text


def test_timed_fit_returns_the_fitted_pipeline_state_and_a_duration():
    pipe = build_pipeline(MODELS["B_word_tfidf_lr"])
    assert timed_fit(pipe, TRAIN, LABELS) >= 0 and hasattr(pipe.steps[-1][1], "coef_")


def test_importing_the_benchmark_does_not_load_torch_or_transformers():
    code = "import sys; sys.path.insert(0, 'src'); import bail_auditor.modeling.devcv.workflow; " \
           "assert 'torch' not in sys.modules and 'transformers' not in sys.modules"
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
