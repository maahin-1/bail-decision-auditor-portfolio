import pandas as pd
import pytest

from bail_auditor.awsdata.ownercheck import agreement_by_group, delegated_reading, verdict_counts


def key():
    return pd.DataFrame({"item_id": ["a", "b", "c", "d"], "group": ["jh_early", "jh_early", "jh_late", "recorded"],
                         "model_label": ["granted", "granted", "granted", "denied"]})


def test_agreement_is_counted_per_group_with_unclear_not_agreeing():
    sheet = pd.DataFrame({"item_id": ["a", "b", "c", "d"], "human_label": ["granted", "unclear", "granted", "denied"]})
    out = agreement_by_group(sheet, key())
    assert out["jh_early"] == {"n": 2, "agree": 1, "disagree": 1} and out["jh_late"] == {"n": 1, "agree": 1, "disagree": 0}
    assert out["recorded"]["agree"] == 1 and out["all"] == {"n": 4, "agree": 3, "disagree": 1}


def test_blank_answers_make_the_sheet_incomplete_and_unknown_answers_are_refused():
    blank = pd.DataFrame({"item_id": ["a", "b", "c", "d"], "human_label": ["granted", "", "granted", "denied"]})
    assert agreement_by_group(blank, key()) == {"status": "incomplete", "blank": 1}
    bad = pd.DataFrame({"item_id": ["a", "b", "c", "d"], "human_label": ["granted", "yes", "granted", "denied"]})
    with pytest.raises(ValueError, match="yes"):
        agreement_by_group(bad, key())


def _groups(total, early):
    return {"all": {"n": 30, "agree": total, "disagree": 30 - total},
            "jharkhand_bail_2020_2021": {"n": 10, "agree": early, "disagree": 10 - early}}


def test_delegated_reading_needs_both_the_overall_and_the_early_jharkhand_bar():
    assert delegated_reading(_groups(27, 9)) == {"consistent": True, "bail_rule_flagged": False}
    assert delegated_reading(_groups(26, 10)) == {"consistent": False, "bail_rule_flagged": False}
    assert delegated_reading(_groups(29, 8)) == {"consistent": False, "bail_rule_flagged": True}


def test_verdict_counts_accept_only_the_three_verdicts_and_report_blanks():
    sheet = pd.DataFrame({"case_id": ["1", "2", "3", "4"], "owner_verdict": ["label_ok", "label_wrong", "arguable", ""]})
    assert verdict_counts(sheet) == {"status": "incomplete", "blank": 1}
    full = sheet.assign(owner_verdict=["label_ok", "label_wrong", "arguable", "label_ok"])
    assert verdict_counts(full) == {"status": "complete", "n": 4, "label_ok": 2, "label_wrong": 1, "arguable": 1}
    with pytest.raises(ValueError, match="maybe"):
        verdict_counts(sheet.assign(owner_verdict=["label_ok", "maybe", "arguable", "arguable"]))
