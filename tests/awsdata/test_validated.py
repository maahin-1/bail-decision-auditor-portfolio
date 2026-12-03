import pandas as pd

from bail_auditor.awsdata.validated import COURTS3, COURTS8, build_validated

K, A, U, R = "High Court of Kerala", "Allahabad High Court", "High Court of Uttarakhand", "High Court Of Rajasthan"


def features():
    rows = [("c1", K, "2024-01-01", "regular"), ("c2", K, "2024-01-02", "regular"), ("c3", K, "2024-01-03", "regular"),
            ("c4", A, "2024-01-04", "anticipatory"), ("c5", U, "2024-01-05", "regular"), ("c6", R, "2024-01-06", None)]
    return pd.DataFrame(rows, columns=["cnr", "court", "decided", "bail_type"])


def retyped():
    return pd.DataFrame({"cnr": ["c1", "c2", "c3"], "court": K, "decided": ["2024-01-01", "2024-01-02", "2024-01-03"],
                         "bail_type_a": ["anticipatory", None, "regular"], "bail_type_b": ["anticipatory", "regular", "regular"]})


def test_without_a_rule_the_court_typed_bail_type_is_kept_and_only_the_named_courts_remain():
    out = build_validated(features(), retyped(), COURTS3, None)
    assert sorted(out["cnr"]) == ["c1", "c2", "c3", "c4", "c5"] and set(out["bail_type"]) == {"regular", "anticipatory"}
    assert out.set_index("cnr").loc["c1", "bail_type"] == "regular"


def test_rule_b_retypes_kerala_and_keeps_every_order():
    out = build_validated(features(), retyped(), COURTS3, "B").set_index("cnr")
    assert len(out) == 5 and out.loc["c1", "bail_type"] == "anticipatory" and out.loc["c2", "bail_type"] == "regular"


def test_rule_a_drops_orders_the_rule_could_not_type_and_leaves_other_courts_alone():
    out = build_validated(features(), retyped(), COURTS3, "A").set_index("cnr")
    assert "c2" not in out.index and len(out) == 4 and out.loc["c4", "bail_type"] == "anticipatory"


def test_rajasthan_is_in_neither_court_set():
    assert R not in COURTS3 and R not in COURTS8 and len(COURTS8) == 8
    assert R not in set(build_validated(features(), retyped(), COURTS8, "B")["court"])
