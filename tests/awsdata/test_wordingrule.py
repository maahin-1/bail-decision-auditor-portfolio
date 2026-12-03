import pandas as pd

from bail_auditor.awsdata.labelshare import labelled_share
from bail_auditor.awsdata.wordingrule import outcome_with_rule, rule_recovered

JH, OTHER = "High Court of Jharkhand", "Orissa High Court"


def table(*rows):
    return pd.DataFrame(rows, columns=["court", "disposal_nature", "bail_type"])


def test_jharkhand_bail_wording_is_granted_and_nothing_else_changes():
    t = table((JH, "Bail", "regular"), (JH, "  Bail ", "regular"), (JH, "Allowed", "regular"), (JH, "Rejected", "regular"),
              (JH, "Disposed Off", "regular"), (JH, None, "regular"), (JH, "Bail Bond", "regular"), (JH, "bail", "regular"))
    assert outcome_with_rule(t).tolist() == ["granted", "granted", "granted", "denied", "other", "other", "other", "other"]
    assert rule_recovered(t).tolist() == [True, True, False, False, False, False, False, False]


def test_the_rule_does_not_apply_to_other_courts():
    t = table((OTHER, "Bail", "regular"), (OTHER, "Allowed", "regular"))
    assert outcome_with_rule(t).tolist() == ["other", "granted"] and not rule_recovered(t).any()


def test_labelled_share_counts_recovered_orders_only_when_the_rule_is_asked_for():
    t = table((JH, "Allowed", "regular"), (JH, "Bail", "regular"), (JH, "Disposed Off", "regular"), (JH, "Dismissed as Withdrawn", "regular"))
    assert labelled_share(t) == {"Jharkhand": 0.25}
    assert labelled_share(t, with_rule=True) == {"Jharkhand": 0.5}
