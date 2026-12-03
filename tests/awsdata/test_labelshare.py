import pandas as pd
import pytest

from bail_auditor.awsdata.labelshare import labelled_share


def _tier(rows):
    return pd.DataFrame(rows, columns=["court", "disposal_nature", "bail_type"])


def test_share_is_orders_with_a_granted_or_denied_outcome_among_regular_and_anticipatory_orders():
    tier = _tier([
        ("High Court of Kerala", "Allowed/Partly Allowed on merits", "regular"),
        ("High Court of Kerala", "Dismissed on merits", "anticipatory"),
        ("High Court of Kerala", "Disposed Off", "regular"),
        ("High Court of Kerala", "Withdrawn", "regular"),
        ("High Court of Kerala", "Allowed/Partly Allowed on merits", "unspecified"),     # not a regular or anticipatory order: ignored
        ("Orissa High Court", "Disposed Off", "regular"),
    ])
    out = labelled_share(tier)
    assert out["Kerala"] == pytest.approx(0.5) and out["Orissa"] == 0.0


def test_a_court_with_no_regular_or_anticipatory_orders_is_left_out():
    assert labelled_share(_tier([("High Court Of Rajasthan", "Allowed", "unspecified")])) == {}


def test_a_court_whose_bail_type_is_read_from_the_text_counts_all_its_orders_when_named():
    tier = _tier([("High Court Of Rajasthan", "ALLOWED", "unspecified"), ("High Court Of Rajasthan", "DISMISSED", "unspecified"),
                  ("High Court Of Rajasthan", "DISPOSED OF", "unspecified"), ("High Court Of Rajasthan", "WITHDRAWN", "unspecified"),
                  ("Orissa High Court", "Allowed", "unspecified")])
    out = labelled_share(tier, text_typed_courts=("High Court Of Rajasthan",))
    assert out == {"Rajasthan": 0.5}                       # the unspecified Orissa order is still ignored
    assert labelled_share(tier) == {}


def test_only_aggregate_shares_come_back():
    out = labelled_share(_tier([("Gauhati High Court", "Allowed", "regular")]))
    assert out == {"Gauhati": 1.0}
