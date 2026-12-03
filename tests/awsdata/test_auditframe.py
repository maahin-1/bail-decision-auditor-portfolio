import pandas as pd

from bail_auditor.awsdata.auditframe import REQUIRED, build_audit_frame_v2


def _features(rows):
    base = dict(bench="b", year=2022, decided=pd.Timestamp("2022-05-05"), n_chars=900, custody_days=None, cancellation_status="false")
    return pd.DataFrame([{**base, **r} for r in rows])


def test_frame_has_the_audit_columns_and_no_case_numbers():
    f = _features([
        dict(cnr="SECRETCNR1", court="Orissa High Court", mapped="granted", bail_type="regular", sections="IPC:302;IPC:34"),
        dict(cnr="SECRETCNR2", court="Orissa High Court", mapped="denied", bail_type="anticipatory", sections="NDPS:20"),
    ])
    out = build_audit_frame_v2(f)
    assert set(REQUIRED) <= set(out.columns)
    assert "SECRETCNR1" not in out.to_csv() and "cnr" not in out.columns
    assert out.case_id.is_unique and out.case_id.str.startswith("awshc_").all()


def test_values_map_to_the_audit_vocabulary():
    f = _features([
        dict(cnr="1", court="Orissa High Court", mapped="granted", bail_type="regular", sections="IPC:302;IPC:34"),
        dict(cnr="2", court="High Court of Kerala", mapped="denied", bail_type="anticipatory", sections="NDPS:20;NDPS:29"),
        dict(cnr="3", court="Bombay High Court", mapped="granted", bail_type="unspecified", sections="POCSO:6;IPC:376"),
        dict(cnr="4", court="Bombay High Court", mapped="granted", bail_type="regular", sections="BNS:318"),
    ])
    out = build_audit_frame_v2(f).set_index(f.cnr.map(lambda c: c).to_numpy()).sort_index()
    by_court_outcome = {(r.region, r.outcome): r for r in out.itertuples()}
    murder = by_court_outcome[("Orissa", "bail_granted")]
    assert (murder.crime_type, murder.bail_type, murder.offense_sections, murder.source_dataset) == ("Murder", "Regular", "302;34", "aws_hc")
    narc = by_court_outcome[("Kerala", "bail_denied")]
    assert (narc.crime_type, narc.bail_type, narc.offense_sections) == ("Narcotics", "Anticipatory", "")
    assert "NDPS" in narc.special_laws
    rows = out[out.region == "Bombay"]
    assert set(rows.bail_type) == {"Unspecified", "Regular"}
    assert rows[rows.bail_type == "Regular"].iloc[0].crime_type == ""           # BNS-only: no category, never guessed
    assert (out.bail_cancellation_case == False).all() and (out.prior_cases == "Unknown").all()   # noqa: E712


def test_ids_are_deterministic_regardless_of_row_order():
    rows = [
        dict(cnr="B", court="Orissa High Court", mapped="granted", bail_type="regular", sections="IPC:302"),
        dict(cnr="A", court="Orissa High Court", mapped="denied", bail_type="regular", sections="IPC:420"),
    ]
    a = build_audit_frame_v2(_features(rows))
    b = build_audit_frame_v2(_features(list(reversed(rows))))
    assert a.reset_index(drop=True).equals(b.reset_index(drop=True))
