import json

import pandas as pd
import pytest

from bail_auditor.dashboard import bundle as B
from bail_auditor.dashboard.orders import OrdersError, build_orders, check_orders


def _features(rows):
    base = dict(bench="cisnc", year=2022, decided=pd.Timestamp("2022-05-17"), custody_days=None, n_chars=900, cancellation_status="false")
    return pd.DataFrame([{**base, **r} for r in rows])


def _links(feats):
    return pd.DataFrame({
        "cnr": feats["cnr"], "decided": feats["decided"], "part_year": feats["year"], "court_code": "21_11",
        "bench": feats["bench"], "pdf_link": [f"court/cnrorders/x/orders/{c}_1_2022-05-17.pdf" for c in feats["cnr"]],
    })


def _doc():
    feats = _features([
        dict(cnr="ZZHC0000000020", court="Orissa High Court", mapped="granted", bail_type="regular", sections="IPC:302;IPC:34"),
        dict(cnr="ZZHC0000000021", court="Orissa High Court", mapped="denied", bail_type="anticipatory", sections="NDPS:20"),
        dict(cnr="ZZHC0000000022", court="Orissa High Court", mapped="granted", bail_type="regular", sections="BNS:318"),       # no category: left out
        dict(cnr="ZZHC0000000023", court="High Court Of Rajasthan", mapped="granted", bail_type="unspecified", sections="IPC:420"),  # bail type unknown: left out
        dict(cnr="ZZHC0000000024", court="High Court of Kerala", mapped="denied", bail_type="regular", sections="IPC:376;POCSO:6",
             decided=pd.Timestamp("2023-01-09"), year=2023),
    ])
    return build_orders(feats, _links(feats))


def test_only_audit_eligible_orders_are_listed_newest_first_with_dictionary_codes():
    doc = _doc()
    assert len(doc["rows"]) == 3
    assert [r[4] for r in doc["rows"]] == [2023, 2022, 2022]                    # newest first
    kerala = doc["rows"][0]
    court, category, bail, outcome, year, month, sections, key = kerala
    assert doc["dicts"]["courts"][court] == "Kerala" and doc["dicts"]["categories"][category] == "Sexual Offense"
    assert doc["dicts"]["bail_types"][bail] == "Regular" and doc["dicts"]["outcomes"][outcome] == "denied"
    assert (year, month, sections) == (2023, 1, "376")                          # substantive IPC only; POCSO shown via category
    assert key == ""                                                            # no link to a sexual-offence order
    other = doc["rows"][1]
    assert other[7].endswith("_1_2022-05-17.pdf")                               # other offense types keep their link


def test_no_name_title_bench_text_or_separate_case_number_field_is_carried():
    text = json.dumps(_doc())
    for forbidden in ("cisnc_", "Vs", "SECRET", "judge", "title", "petitioner"):
        assert forbidden not in text
    assert "cnr" not in {k.lower() for k in _doc()} and all(len(r) == 8 for r in _doc()["rows"])


def test_checker_refuses_a_row_with_a_bad_key_a_bad_index_or_a_text_field():
    doc = _doc()
    check_orders(doc)
    bad_key = json.loads(json.dumps(doc)); bad_key["rows"][0][7] = "https://example.com/x.pdf"
    bad_idx = json.loads(json.dumps(doc)); bad_idx["rows"][0][0] = 99
    bad_txt = json.loads(json.dumps(doc)); bad_txt["rows"][0][6] = "Raju Kumar vs State"
    bad_len = json.loads(json.dumps(doc)); bad_len["rows"][0].append("extra")
    for broken in (bad_key, bad_idx, bad_txt, bad_len):
        with pytest.raises(OrdersError):
            check_orders(broken)


def test_bundle_carries_a_small_summary_and_writes_orders_json_with_a_hash(inputs, tmp_path):
    doc = _doc()
    bundle = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"], orders=doc)
    assert bundle["orders"]["n"] == 3 and bundle["orders"]["min_cell"] == 5 and "rows" not in bundle["orders"]
    out = tmp_path / "out"
    manifest = B.write_bundle(bundle, out, orders=doc)
    assert sorted(p.name for p in out.iterdir()) == ["bundle.json", "manifest.json", "orders.json"]
    import hashlib
    assert manifest["orders_sha256"] == hashlib.sha256((out / "orders.json").read_bytes()).hexdigest()
    plain = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"])
    assert plain["orders"] is None


from bail_auditor.dashboard.orders import apply_bail_type


def test_retyped_courts_take_the_text_based_bail_type_and_lose_orders_with_no_type():
    feats = _features([
        dict(cnr="K1", court="High Court of Kerala", mapped="granted", bail_type="regular", sections="IPC:302"),
        dict(cnr="K2", court="High Court of Kerala", mapped="denied", bail_type="regular", sections="IPC:302"),
        dict(cnr="K3", court="High Court of Kerala", mapped="granted", bail_type="regular", sections="IPC:302"),
        dict(cnr="A1", court="Allahabad High Court", mapped="granted", bail_type="regular", sections="IPC:302"),
    ])
    typed = pd.DataFrame({"cnr": ["K1", "K2", "K3"], "decided": feats["decided"].iloc[:3].to_numpy(),
                          "bail_type_a": ["anticipatory", None, "regular"], "bail_type_b": ["anticipatory", "regular", "regular"]})
    out = apply_bail_type(feats, typed, "bail_type_a")
    assert dict(zip(out["cnr"], out["bail_type"])) == {"K1": "anticipatory", "K3": "regular", "A1": "regular"}
    assert list(out.columns) == list(feats.columns)


def test_a_sexual_offence_order_keeps_its_row_for_counts_but_never_carries_a_link():
    doc = _doc()
    sexual = doc["dicts"]["categories"].index("Sexual Offense")
    rows = [r for r in doc["rows"] if r[1] == sexual]
    assert rows and all(r[7] == "" for r in rows)
    check_orders(doc)
    leaking = json.loads(json.dumps(doc))
    for r in leaking["rows"]:
        if r[1] == sexual:
            r[7] = "data/pdf/year=2023/court=21_11/bench=cisnc/ZZHC0000000024_1_2022-05-17.pdf"
    with pytest.raises(OrdersError):
        check_orders(leaking)


def test_orders_listed_only_for_the_primary_population_and_a_table_without_status_is_refused():
    rows = [dict(cnr=f"O{i}", court="Orissa High Court", mapped="granted", bail_type="regular", sections="IPC:302", cancellation_status=s)
            for i, s in enumerate(["false", "true", "unknown"])]
    feats = _features(rows)
    assert len(build_orders(feats, _links(feats))["rows"]) == 1
    plain = feats.drop(columns=["cancellation_status"])
    with pytest.raises(OrdersError, match="cancellation_status"):
        build_orders(plain, _links(plain))
