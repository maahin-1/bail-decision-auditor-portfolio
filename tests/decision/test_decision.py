import json

import numpy as np
import pandas as pd
import pytest

from frames import build_decision_frame as make_frame

from bail_auditor.decision import arms
from bail_auditor.decision.baseline import PRIMARY, baseline_arms, recalibrate_on_validation
from bail_auditor.decision.data import (EXPORT_COLUMNS, build_experiment_frame, export_columns_only, jsonl_rows,
                                        load_experiment_csv, split_frames)
from bail_auditor.decision.experiment import DecisionConfig, run_experiment, verdict
from bail_auditor.decision.metrics import (accuracy_at, brier, ece, log_loss, macro_f1_at, paired_brier_difference,
                                           reliability, summarize)

CFG = DecisionConfig(n_boot=300)


def test_metrics_match_hand_computed_values():
    y, p = [1, 0, 1, 1], [0.9, 0.2, 0.6, 0.4]
    assert brier(y, p) == pytest.approx((0.01 + 0.04 + 0.16 + 0.36) / 4)
    assert log_loss([1, 0], [0.5, 0.5]) == pytest.approx(np.log(2))
    assert macro_f1_at([1, 1, 0, 0], [0.9, 0.8, 0.2, 0.1]) == 1.0 and accuracy_at(y, p) == 0.75
    assert ece([1, 1, 0, 0], [1.0, 1.0, 0.0, 0.0]) == 0.0
    assert ece([1, 0], [0.5, 0.5]) == pytest.approx(0.0)
    assert ece([0, 0, 0, 0], [0.9, 0.9, 0.9, 0.9]) == pytest.approx(0.9)
    assert reliability([1, 0, 1], [0.05, 0.95, 0.95])[-1]["n"] == 2
    with pytest.raises(ValueError):
        brier([1, 0], [1.2, 0.1])
    with pytest.raises(ValueError):
        brier([], [])


def test_paired_difference_is_positive_for_a_better_arm_and_reproducible():
    rng = np.random.default_rng(1)
    y = (rng.random(400) < 0.5).astype(int)
    good = np.clip(y * 0.8 + 0.1, 0, 1)
    bad = np.full(400, 0.5)
    d1 = paired_brier_difference(y, bad, good, 500, 7)
    d2 = paired_brier_difference(y, bad, good, 500, 7)
    assert d1 == d2 and d1["difference"] > 0.1 and d1["ci_low"] > 0
    assert paired_brier_difference(y, good, good, 500, 7)["difference"] == 0.0


def test_baseline_arms_learn_the_signal_and_calibration_does_not_hurt():
    train, val, test = split_frames(make_frame())
    arms_out = baseline_arms(train, val, test)
    assert set(arms_out) == {"constant", "tfidf_lr", PRIMARY, "tfidf_lr_isotonic"}
    y = test["label"].to_numpy()
    assert brier(y, arms_out[PRIMARY]) < brier(y, arms_out["constant"])
    assert all(len(p) == len(test) and np.isfinite(p).all() and ((0 <= p) & (p <= 1)).all()
               for p in arms_out.values())


def test_recalibration_repairs_an_overconfident_model():
    rng = np.random.default_rng(2)
    y_val, y_test = (rng.random(300) < 0.6).astype(int), (rng.random(300) < 0.6).astype(int)
    over = lambda y: np.where(rng.random(len(y)) < 0.7, y, 1 - y) * 0.98 + 0.01  # noqa: E731
    p_val, p_test = over(y_val), over(y_test)
    fixed = recalibrate_on_validation(p_val, y_val, p_test)
    assert brier(y_test, fixed) < brier(y_test, p_test)


def test_export_has_exactly_the_five_columns_and_the_csv_roundtrips(tmp_path):
    frame = make_frame()
    extra = frame.assign(court="secret court")
    assert list(export_columns_only(extra).columns) == list(EXPORT_COLUMNS)
    with pytest.raises(ValueError):
        export_columns_only(frame.drop(columns=["text"]))
    path = tmp_path / "d.csv"
    frame.to_csv(path, index=False)
    assert len(load_experiment_csv(path)) == len(frame)
    extra.to_csv(path, index=False)
    with pytest.raises(ValueError, match="unexpected columns"):
        load_experiment_csv(path)


def test_experiment_frame_reuses_the_phase2_masking_and_splits():
    unified = pd.DataFrame({
        "case_id": [f"u{i}" for i in range(120)],
        "source_dataset": ["bail1200"] * 100 + ["ildc"] * 20,
        "fact_summary": [f"facts {i} bail was granted to the applicant" if i % 2 else f"facts {i}" for i in range(120)],
        "outcome": ["bail_granted" if i % 3 else "bail_denied" for i in range(120)],
    })
    frame = build_experiment_frame(unified, mode="historical")
    assert list(frame.columns) == list(EXPORT_COLUMNS) and set(frame["split"]) == {"train", "val", "test"}
    assert not frame["text"].str.contains("granted", case=False).any()  # outcome phrase masked
    assert sorted(frame["case_id"]) == sorted(unified["case_id"])


def test_training_row_formats_for_the_two_decision_models():
    frame = make_frame(n_train=3, n_val=1, n_test=1)
    train, _, _ = split_frames(frame)
    laya_row = jsonl_rows(train)[0]
    assert laya_row["questions"]["granted"]["type"] == "noul" and isinstance(laya_row["expected"]["granted"], bool)
    kev_row = arms.kev_jsonl_rows(train)[0]
    assert kev_row["questions"]["granted"]["label"] is laya_row["expected"]["granted"] and "expected" not in kev_row


def test_write_jsonl_and_find_noul_handle_plausible_response_shapes(tmp_path):
    path = arms.write_jsonl([{"a": 1}, {"b": "é"}], tmp_path / "x" / "t.jsonl")
    assert [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] == [{"a": 1}, {"b": "é"}]
    for shape in ({"answers": {"granted": {"noul": 0.7}}}, {"nouls": {"granted": {"noul": 0.7, "x": 1}}},
                  {"granted": {"noul": 0.7}}, {"results": [{"id": 1}, {"granted": {"noul": 0.7}}]}):
        assert arms.find_noul(shape) == 0.7
    with pytest.raises(ValueError):
        arms.find_noul({"answers": {"other": {"noul": 0.7}}})
    with pytest.raises(ValueError):
        arms.find_noul({"answers": {"granted": {"noul": 1.4}}})


def test_verdict_rules():
    good = {"difference": 0.02, "ci_low": 0.005, "ci_high": 0.03}
    assert verdict(good, 0.70, CFG) == "passes"
    assert verdict(good, 0.60, CFG) == "inconclusive"                               # macro-F1 guard (absolute 0.695) fails
    assert verdict({**good, "ci_low": -0.01}, 0.70, CFG) == "inconclusive"          # interval includes zero
    assert verdict({"difference": 0.004, "ci_low": 0.0, "ci_high": 0.01}, 0.70, CFG) == "no improvement"


def fake_arm(quality):
    def run(train, val, test):
        rng = np.random.default_rng(3)

        def probs(frame):
            y = frame["label"].to_numpy()
            return np.clip(np.where(rng.random(len(y)) < quality, y, 1 - y) * 0.8 + 0.1, 0, 1)

        return probs(val), probs(test)

    return run


def test_run_experiment_scores_arms_against_the_baseline_and_writes_aggregates_only(tmp_path):
    frame = make_frame(n_train=400, n_val=100, n_test=300, signal=0.65)
    report = run_experiment(frame, {"strong": fake_arm(0.95), "weak": fake_arm(0.5)}, CFG, tmp_path,
                            {"smoke": False})
    assert report["bar_verdicts"]["strong"] == "passes" and report["bar_verdicts"]["weak"] == "no improvement"
    assert set(report["arms"]["strong"]) == {"raw", "val_platt"} and set(report["arms"][PRIMARY]) == {"raw"}
    assert report["split_sizes"] == {"train": 400, "val": 100, "test": 300}
    text = (tmp_path / "decision_experiment.json").read_text(encoding="utf-8")
    parsed = json.loads(text)
    assert "NaN" not in text and parsed["baseline_arm"] == PRIMARY

    def longest_list(node):
        if isinstance(node, list):
            return max([len(node)] + [longest_list(x) for x in node])
        if isinstance(node, dict):
            return max([0] + [longest_list(v) for v in node.values()])
        return 0

    assert longest_list(parsed) < 300  # nothing per-case: the longest list is a short caveat or bin list


def test_a_worse_arm_gets_no_improvement_and_smoke_runs_are_labelled(tmp_path):
    frame = make_frame(n_train=400, n_val=100, n_test=300, signal=0.9)
    report = run_experiment(frame, {"worse": lambda tr, va, te: (np.full(len(va), 0.5), np.full(len(te), 0.5))}, CFG,
                            tmp_path, {"smoke": True}, "decision_experiment_smoke.json")
    assert report["bar_verdicts"]["worse"] == "no improvement"
    assert report["arms"]["worse"]["raw"]["vs_baseline"]["difference"] < 0
    assert report["label"].startswith("SMOKE RUN, NOT A RESULT")
    assert [p.name for p in tmp_path.iterdir()] == ["decision_experiment_smoke.json"]


def test_free_port_is_unused_and_stop_kills_the_whole_process_group():
    import socket
    import subprocess
    import sys

    port = arms.free_port()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))      # nothing else holds it
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"], start_new_session=True)
    arms._stop(process, grace=10)
    assert process.poll() is not None
    arms._stop(process)                     # already stopped: no error


def test_a_model_arm_returning_the_wrong_number_of_probabilities_is_refused():
    frame = make_frame(n_train=60, n_val=20, n_test=20)
    with pytest.raises(ValueError, match="wrong number"):
        run_experiment(frame, {"bad": lambda tr, va, te: ([0.5], [0.5])}, CFG)


def test_run_is_deterministic():
    frame = make_frame(seed=4)
    a = run_experiment(frame, {"x": fake_arm(0.9)}, CFG)
    b = run_experiment(frame, {"x": fake_arm(0.9)}, CFG)
    assert a == b
