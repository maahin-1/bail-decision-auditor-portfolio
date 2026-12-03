import pytest

from bail_auditor.awsdata.baitype import lenient_bail_type, text_bail_type


def test_lenient_rule_calls_regular_when_no_anticipatory_marker_appears():
    assert lenient_bail_type("The petitioner is in custody and prays for bail.") == "regular"
    assert lenient_bail_type("application u/s 439 Cr.P.C.") == "regular"
    assert lenient_bail_type("anticipatory bail under Section 438") == "anticipatory"
    assert lenient_bail_type("under Section 438 and also Section 439") is None
    assert lenient_bail_type("") is None and lenient_bail_type(None) is None


@pytest.mark.parametrize("text", [
    "This is an application for anticipatory bail under Section 438 of the Code.",
    "Bail application u/s. 438 Cr.P.C. is filed apprehending arrest.",
    "petition under Sec. 438 CrPC",
    "application under section 482 of the Bharatiya Nagarik Suraksha Sanhita, 2023",
    "ANTICIPATORY BAIL",
])
def test_anticipatory_markers_alone_give_anticipatory(text):
    assert text_bail_type(text) == "anticipatory"


@pytest.mark.parametrize("text", [
    "Application for regular bail under Section 439 of the Code of Criminal Procedure.",
    "petitioner seeks bail u/s 439 Cr.P.C.",
    "application under section 483 of the Bharatiya Nagarik Suraksha Sanhita",
    "Sec. 439 CrPC",
])
def test_regular_markers_alone_give_regular(text):
    assert text_bail_type(text) == "regular"


def test_both_or_neither_is_unknown():
    assert text_bail_type("under Section 438 and also Section 439") is None
    assert text_bail_type("The petitioner is in custody and prays for bail.") is None
    assert text_bail_type("") is None and text_bail_type(None) is None


def test_other_section_numbers_do_not_count():
    assert text_bail_type("offence under Section 4380 and Section 14390") is None
    assert text_bail_type("Section 43 and Section 49") is None


def test_case_and_whitespace_do_not_matter():
    assert text_bail_type("SECTION\n 438   OF THE CODE") == "anticipatory"
