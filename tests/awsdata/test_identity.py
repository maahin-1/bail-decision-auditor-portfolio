import pandas as pd
import pytest

from bail_auditor.awsdata.auditframe import build_audit_frame_v2
from bail_auditor.awsdata.identity import IdentityError, add_order_uid, legacy_case_id_map, order_uid


def table(cnrs, extra=None):
    rows = [dict(cnr=c, court="Orissa High Court", bench="b", year=2022, decided=pd.Timestamp("2022-05-05"), mapped="granted",
                 bail_type="regular", sections="IPC:302", n_chars=900, custody_days=None, cancellation_status="false") for c in cnrs]
    return pd.DataFrame(rows + (extra or []))


def test_the_uid_is_stable_private_looking_and_does_not_depend_on_other_rows():
    a = order_uid("OD01", pd.Timestamp("2022-05-05"), "b")
    assert a == order_uid("OD01", "2022-05-05", "b") and a.startswith("o_") and len(a) == 18 and "OD01" not in a
    assert order_uid("OD02", "2022-05-05", "b") != a and order_uid("OD01", "2022-05-06", "b") != a and order_uid("OD01", "2022-05-05", "c") != a
    before = add_order_uid(table(["A", "C"]))
    after = add_order_uid(table(["A", "B", "C"]))                # an order added in between: A and C keep their ids
    ids = lambda t: dict(zip(t["cnr"], t["order_uid"]))          # noqa: E731
    assert ids(before)["A"] == ids(after)["A"] and ids(before)["C"] == ids(after)["C"]


def test_the_sequential_case_id_moves_when_an_order_is_added_which_is_why_it_is_not_the_identity():
    before = build_audit_frame_v2(table(["A", "C"]))
    after = build_audit_frame_v2(table(["A", "B", "C"]))
    assert before["case_id"].tolist() == ["awshc_000000", "awshc_000001"] and after["case_id"].tolist() == ["awshc_000000", "awshc_000001", "awshc_000002"]
    c_before = legacy_case_id_map(table(["A", "C"])).set_index("order_uid")["legacy_case_id"]
    c_after = legacy_case_id_map(table(["A", "B", "C"])).set_index("order_uid")["legacy_case_id"]
    uid_c = order_uid("C", "2022-05-05", "b")
    assert c_before[uid_c] == "awshc_000001" and c_after[uid_c] == "awshc_000002"


def test_missing_key_parts_and_duplicate_keys_are_refused():
    with pytest.raises(IdentityError):
        order_uid(None, "2022-05-05", "b")
    with pytest.raises(IdentityError, match="lacks key columns"):
        add_order_uid(table(["A"]).drop(columns=["bench"]))
    with pytest.raises(IdentityError, match="ambiguous"):
        add_order_uid(table(["A", "A"]))


def test_a_legacy_review_migrates_only_against_the_exact_table_it_was_keyed_from():
    from bail_auditor.awsdata.identity import migrate_legacy_ids, table_fingerprint
    old = table(["A", "C"])
    fingerprint = table_fingerprint(old)
    review = pd.DataFrame({"case_id": ["awshc_000001"], "verdict": ["label_ok"]})          # keyed when C was number 1
    migrated = migrate_legacy_ids(review, "case_id", old, fingerprint)
    assert migrated["order_uid"].iloc[0] == order_uid("C", "2022-05-05", "b")
    grown = table(["A", "B", "C"])                                                          # an order was added: number 1 is now B
    with pytest.raises(IdentityError, match="fingerprint differs"):
        migrate_legacy_ids(review, "case_id", grown, fingerprint)
    with pytest.raises(IdentityError, match="no table fingerprint"):
        migrate_legacy_ids(review, "case_id", old, None)
    with pytest.raises(IdentityError, match="not in the table"):
        migrate_legacy_ids(review.assign(case_id="awshc_000009"), "case_id", old, fingerprint)
