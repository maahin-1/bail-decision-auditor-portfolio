import pytest

from bail_auditor.awsdata.proceeding import MIN_HEADING_CHARS, as_nullable_bool, cancellation_status

PAD = " Applicant versus State of Uttar Pradesh through Principal Secretary Home Lucknow. " * 5


def test_a_cancellation_heading_is_true():
    for cue in ("Application for cancellation of bail", "APPLICATION U/S 439(2) CR.P.C.", "Bail Cancellation Application No. 4",
                "application to cancel the bail granted", "483 (3) BNSS application",
                "for cancellation of anticipatory bail"):
        assert cancellation_status("IN THE HIGH COURT. " + cue + "." + PAD) == ("true", "heading_cue"), cue


def test_an_ordinary_bail_heading_is_false_by_rule():
    assert cancellation_status("Criminal Misc. Bail Application under Section 439 Cr.P.C." + PAD) == ("false", "heading_no_cue")


def test_a_cue_past_the_heading_window_is_not_read():
    far = "Criminal Misc. Bail Application." + " filler" * 400 + " the State may seek cancellation of bail if conditions are breached."
    assert cancellation_status(far) == ("false", "heading_no_cue")


def test_no_or_too_little_text_is_unknown_never_false():
    assert cancellation_status("") == ("unknown", "no_usable_heading")
    assert cancellation_status(None) == ("unknown", "no_usable_heading")
    assert cancellation_status("x" * (MIN_HEADING_CHARS - 1)) == ("unknown", "no_usable_heading")


def test_three_states_map_to_true_false_none():
    assert as_nullable_bool("true") is True and as_nullable_bool("false") is False and as_nullable_bool("unknown") is None
    with pytest.raises(ValueError):
        as_nullable_bool("maybe")
