import pandas as pd
import pytest

from bail_auditor.awsdata.spotcheck import score_spot

CLASS_N = {"granted": 60, "denied": 60}


def _keys(n_agreed_g=10, n_agreed_d=10, differ=()):
    rows = [(f"a{i}", "granted", "granted", "agreed") for i in range(n_agreed_g)]
    rows += [(f"d{i}", "denied", "denied", "agreed") for i in range(n_agreed_d)]
    rows += [(f"x{i}", mapped, reader, "differ") for i, (mapped, reader) in enumerate(differ)]
    return pd.DataFrame(rows, columns=["item_id", "mapped", "model_label", "kind"])


def _sheet(key, answers=None, default=None):
    answers = answers or {}
    return pd.DataFrame({"item_id": key["item_id"], "human_label": [answers.get(i, default if default is not None else m)
                                                                    for i, m in zip(key["item_id"], key["mapped"])]})


def test_owner_agrees_with_every_agreed_item_and_there_are_no_differences_so_the_court_is_validated():
    key = _keys()
    out = score_spot(_sheet(key), key, CLASS_N)
    assert out["agreed"] == {"n": 20, "owner_agrees": 20} and out["status"] == "validated"


def test_two_misses_in_twenty_still_pass_three_fail():
    key = _keys()
    two = score_spot(_sheet(key, {"a0": "denied", "d0": "granted"}), key, CLASS_N)
    three = score_spot(_sheet(key, {"a0": "denied", "d0": "granted", "d1": "unclear"}), key, CLASS_N)
    assert two["status"] == "validated" and three["status"] == "not_validated"


def test_unclear_from_the_owner_on_an_agreed_item_counts_as_a_miss():
    key = _keys()
    out = score_spot(_sheet(key, {"a0": "unclear"}), key, CLASS_N)
    assert out["agreed"]["owner_agrees"] == 19


def test_where_they_differ_the_owner_is_truth_and_a_label_the_owner_rejects_lowers_class_accuracy():
    key = _keys(differ=[("denied", "unclear")] * 7)
    sheet = _sheet(key, {f"x{i}": "granted" for i in range(7)})        # owner says granted: mapped "denied" was wrong
    out = score_spot(sheet, key, CLASS_N)
    assert out["classes"]["denied"] == {"n": 60, "wrong": 7, "accuracy": pytest.approx(53 / 60)}
    assert out["status"] == "not_validated"


def test_owner_siding_with_the_mapped_label_on_a_difference_keeps_the_class_clean():
    key = _keys(differ=[("denied", "unclear")] * 7)
    out = score_spot(_sheet(key), key, CLASS_N)           # owner answers = mapped
    assert out["classes"]["denied"]["wrong"] == 0 and out["status"] == "validated"


def test_blank_answers_make_the_sheet_incomplete():
    key = _keys()
    out = score_spot(_sheet(key, {"a0": ""}), key, CLASS_N)
    assert out["status"] == "incomplete" and out["blank"] == 1


def test_an_unknown_answer_is_refused():
    key = _keys()
    with pytest.raises(ValueError):
        score_spot(_sheet(key, {"a0": "maybe"}), key, CLASS_N)


def test_an_owner_rejection_of_an_agreed_item_lowers_class_accuracy_too():
    key = _keys(n_agreed_d=20, differ=[("denied", "unclear")] * 5)
    answers = {f"x{i}": "granted" for i in range(5)}                  # 5 rejections among the differing items
    answers |= {"d0": "granted", "d1": "granted"}                     # 2 more among the agreed items
    out = score_spot(_sheet(key, answers), key, CLASS_N)
    assert out["classes"]["denied"] == {"n": 60, "wrong": 7, "accuracy": pytest.approx(53 / 60)}
    assert out["status"] == "not_validated"


def test_a_sheet_missing_differing_items_is_incomplete_not_validated():
    key = _keys(differ=[("denied", "unclear")] * 7)
    sheet = _sheet(key)
    sheet = sheet[~sheet["item_id"].str.startswith("x")]               # all the differing items dropped
    out = score_spot(sheet, key, CLASS_N)
    assert out["status"] == "incomplete" and out["missing"] == 7
