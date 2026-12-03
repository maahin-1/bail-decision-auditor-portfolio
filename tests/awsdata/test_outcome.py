import pytest

from bail_auditor.awsdata.outcome import DENIED, GRANTED, OTHER, map_outcome


@pytest.mark.parametrize("value", [
    "Allowed", "ALLOWED", "APPLICATION ALLOWED", "Granted", "GRANTED", "BAIL GRANTED", "ANTICIPATORY BAIL GRANTED",
    "ALLOWED ON CONDITION", "Allowed/Partly Allowed on merits", "Allowed/Partly Allowed on merits/Granted",
    "Admitted/Allowed/Granted/Rule Absolute", "  allowed  ",
])
def test_explicit_grant_wording_is_granted(value):
    assert map_outcome(value) == GRANTED


@pytest.mark.parametrize("value", [
    "Dismissed on merits", "Dismissed on merits/Rejected", "Rejected", "REJECTED", "DISMISSED", "Dismissed", "Dismised",
    "BAIL REJECTED", "ANTICIPATORY BAIL REJECTED", "Rejected at Admission stage",
])
def test_explicit_denial_wording_is_denied(value):
    assert map_outcome(value) == DENIED


@pytest.mark.parametrize("value", [
    "Disposed Off", "DISPOSED OF", "Disposed-Off", "Closed", "Bail", "Confirmed",                       # say nothing about the result
    "Withdrawn", "Dismissed as Withdrawn", "DISMISSED AS WITHDRAWN", "Allowed To be withdrawn",          # withdrawn beats allowed
    "ALLOWED TO BE WITHDRAWN AT ADMISSION STAGE", "DISPOSED OFF AS A WITHDRAWN",
    "DISMISSED AS INFRUCTUOUS", "Dismissed  As infractuous", "Infructuous", "DISMISSED AS NOT PRESSED", "Not Pressed", "NOT-PRESSED",
    "Dismiss other than merit(DD/Non Prosec./Abated)", "Dissmiss For Default/Non-Prosecution", "DISMISSED IN DEFAULT",
    "Dismissed For Non-prosecution", "DISMISSED FOR NON PROSECUTION", "Dismissed As Not Maintainable",
    "PARTLY ALLOWED", "Partly Allowed", "ALLOWED IN PART", "Appeal Is Partly Allowed", "PARTLY ALLOWED AND PARTLY DISMISSED",
    "BAIL GRANTED / REJECTED", "ALLOWED AND REMANDED", "Allowed with modification", "Dismissed with modification",
    "Transferred to Allahabad High Court", "ABATED", "MODIFIED", "Reversed", "Converted",
    "", None, "something nobody has seen before",
])
def test_everything_else_is_other_and_never_granted_or_denied(value):
    assert map_outcome(value) == OTHER


@pytest.mark.parametrize("value", ["Not Allowed", "NOT GRANTED", "not allowed on merits", "Disallowed", "Not Granted/Rejected"])
def test_a_negated_grant_word_is_never_granted(value):
    assert map_outcome(value) == OTHER
