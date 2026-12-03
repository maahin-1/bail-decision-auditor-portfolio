import pandas as pd
import pytest

from bail_auditor.awsdata.recover import in_pool, recover_label, coverage


@pytest.mark.parametrize("wording", [
    "Disposed Off", "Disposed Of", "DISPOSED OFF", "disposed of", "Disposed off/Decided on merits", "", None, "Bail", " bail ",
])
def test_pool_takes_the_disposed_family_blank_and_bail(wording):
    assert in_pool(wording)


@pytest.mark.parametrize("wording", [
    "Withdrawn", "Dismissed as Withdrawn", "DISMISSED AS INFRUCTUOUS", "CLOSED", "Allowed To be withdrawn",
    "Dismiss other than merit(DD/Non Prosec./Abated)", "Allowed", "Dismissed on merits", "Partly Allowed",
])
def test_pool_leaves_out_withdrawn_closed_and_already_labelled_wording(wording):
    assert not in_pool(wording)


@pytest.mark.parametrize("wording", ["DISPOSED OFF AS A WITHDRAWN", "Disposed of as infructuous", "Disposed off as not pressed"])
def test_pool_leaves_out_disposed_wording_that_says_withdrawn_or_infructuous(wording):
    assert not in_pool(wording)


GRANT = "Heard. The application is hereby allowed. The petitioner shall be released on bail on furnishing bond."
DENY = "Heard. For the reasons above, the bail application is dismissed."


def test_clear_operative_sentence_gives_the_label():
    assert recover_label("x " * 50 + GRANT) == "granted"
    assert recover_label("x " * 50 + DENY) == "denied"


def test_no_call_when_neither_or_both_signals_appear():
    assert recover_label("The matter is listed on the next date.") is None
    assert recover_label(GRANT + " " + DENY) is None
    assert recover_label("") is None and recover_label(None) is None


@pytest.mark.parametrize("extra", [
    "The petition is dismissed as withdrawn.", "Dismissed as infructuous.", "The prayer is not pressed.",
    "Petition is partly allowed.", "Allowed in part.", "Bail is granted with modification of condition 3.",
    "Dismissed for default.", "Dismissed for non-prosecution.", "Dismissed with liberty to move again.", "The case abates.",
])
def test_guard_words_stop_a_call(extra):
    assert recover_label("x " * 50 + extra) is None


def test_coverage_counts_per_court_and_wording_with_no_text_kept():
    frame = pd.DataFrame({
        "court": ["A", "A", "A", "B"], "wording": ["Disposed Off", "Disposed Off", "Bail", "Disposed Of"],
        "label": ["granted", None, "denied", None],
    })
    out = coverage(frame)
    a = out[("A", "Disposed Off")]
    assert (a["n"], a["called"], a["granted"], a["denied"]) == (2, 1, 1, 0)
    assert out[("B", "Disposed Of")]["called"] == 0
