import pandas as pd
import pytest

from bail_auditor.awsdata.bail import bail_type, is_bail
from bail_auditor.awsdata.slim import FORBIDDEN, slim_frame


def _raw(rows):
    base = dict(
        court_code="1~1", description="SECRET order text", judge="HON'BLE MR JUSTICE SECRET", raw_html="<b>x</b>",
        pdf_exists=False, court="Allahabad High Court",
    )
    return pd.DataFrame([{**base, **r} for r in rows])


def test_slim_drops_forbidden_columns_and_keeps_only_structure():
    raw = _raw([
        dict(title="BAIL/1/2023 of Alpha Vs State", cnr="UPHC1", date_of_registration="10-07-2023",
             decision_date=pd.Timestamp("2023-07-26"), disposal_nature="Allowed", pdf_link="a.pdf"),
    ])
    out = slim_frame(raw, "lucknow")
    assert not set(FORBIDDEN) & set(out.columns)
    assert list(out.columns) == ["cnr", "court", "bench", "registered", "decided", "year", "disposal_nature", "prefix", "pdf_link"]
    row = out.iloc[0]
    assert row.prefix == "BAIL" and row.bench == "lucknow" and row.year == 2023
    assert row.registered == pd.Timestamp("2023-07-10")            # day-first
    assert "Alpha" not in out.to_csv() and "SECRET" not in out.to_csv()


def test_slim_dedupes_same_cnr_and_decision_date_and_survives_blank_dates():
    raw = _raw([
        dict(title="BAIL/1/2023 of A Vs B", cnr="C1", date_of_registration="01-01-2023", decision_date=pd.Timestamp("2023-02-02"), disposal_nature="Allowed", pdf_link="a"),
        dict(title="BAIL/1/2023 of A Vs B", cnr="C1", date_of_registration="01-01-2023", decision_date=pd.Timestamp("2023-02-02"), disposal_nature="Allowed", pdf_link="a"),
        dict(title="BAIL/2/2023 of C Vs D", cnr="C2", date_of_registration=None, decision_date=pd.NaT, disposal_nature=None, pdf_link="b"),
    ])
    out = slim_frame(raw, "x")
    assert len(out) == 2
    assert pd.isna(out[out.cnr == "C2"].iloc[0].registered)


def test_slim_prefix_is_text_before_first_slash_and_blank_when_absent():
    raw = _raw([
        dict(title="WP(C)/25/2023 of MISS X Vs STATE", cnr="C1", date_of_registration="01-01-2023", decision_date=pd.Timestamp("2023-02-02"), disposal_nature="Dismissed", pdf_link="a"),
        dict(title="Untitled matter", cnr="C2", date_of_registration="01-01-2023", decision_date=pd.Timestamp("2023-02-03"), disposal_nature="Dismissed", pdf_link="b"),
    ])
    out = slim_frame(raw, "x").set_index("cnr")
    assert out.loc["C1", "prefix"] == "WP(C)"
    assert out.loc["C2", "prefix"] == "Untitled matter"            # no slash: whole title, never matches a whitelist


@pytest.mark.parametrize("court,prefix", [
    ("Allahabad High Court", "BAIL"), ("Allahabad High Court", "ABAIL"), ("Allahabad High Court", "BAILC"),
    ("Bombay High Court", "BA"), ("Bombay High Court", "ABA"), ("High Court of Kerala", "Bail Appl."),
    ("Orissa High Court", "BLAPL"), ("Orissa High Court", "ABLAPL"), ("High Court of Jharkhand", "B.A."),
    ("High Court of Jharkhand", "A.B.A."), ("Gauhati High Court", "Bail Appln."), ("Gauhati High Court", "AB"),
    ("High Court Of Rajasthan", "CRLMB"), ("High Court of Himachal Pradesh", "CRMPM"),
    ("High Court of Delhi", "BAIL APPLN."), ("High Court of Jammu and Kashmir", "Bail App"),
    ("High Court of Uttarakhand", "BA1"), ("High Court of Tripura", "BA"),
])
def test_tier_a_pairs_are_bail(court, prefix):
    assert is_bail(court, prefix)
    assert is_bail(court.upper(), f"  {prefix.lower()}  ")        # case and spacing do not matter


@pytest.mark.parametrize("court,prefix", [
    ("High Court of Punjab and Haryana", "CRM-M"), ("High Court of Madhya Pradesh", "MCRC"),
    ("Patna High Court", "CR. MISC."), ("Madras High Court", "CRL OP"),
    ("Bombay High Court", "WP"), ("Allahabad High Court", "WRIC"), ("Allahabad High Court", ""),
    ("Bombay High Court", "Sainath S/O Raghunath Bailwad"), ("Unknown Court", "BAIL"),
    ("Allahabad High Court", None),
])
def test_mixed_criminal_misc_codes_and_party_text_are_not_bail(court, prefix):
    assert not is_bail(court, prefix)


def test_bail_type_regular_anticipatory_and_unspecified():
    assert bail_type("Allahabad High Court", "BAIL") == "regular"
    assert bail_type("Allahabad High Court", "ABAIL") == "anticipatory"
    assert bail_type("Bombay High Court", "BA") == "regular"
    assert bail_type("Bombay High Court", "ABA") == "anticipatory"
    assert bail_type("High Court of Jharkhand", "A.B.A.") == "anticipatory"
    assert bail_type("Orissa High Court", "ABLAPL") == "anticipatory"
    assert bail_type("High Court Of Rajasthan", "CRLMB") == "unspecified"
    assert bail_type("High Court of Delhi", "BAIL APPLN.") == "unspecified"
    assert bail_type("Bombay High Court", "WP") is None


def test_build_slim_writes_per_year_tables_and_a_hash_manifest(tmp_path):
    from bail_auditor.awsdata.slim import build_slim

    raw = tmp_path / "raw"
    raw.mkdir()
    one = _raw([dict(title="BAIL/1/2023 of A Vs B", cnr="C1", date_of_registration="01-01-2023",
                     decision_date=pd.Timestamp("2023-02-02"), disposal_nature="Allowed", pdf_link="a")])
    two = _raw([dict(title="BA/2/2024 of C Vs D", cnr="C2", date_of_registration="01-01-2024",
                     decision_date=pd.Timestamp("2024-03-03"), disposal_nature="Dismissed", pdf_link="b")])
    one.to_parquet(raw / "year=2023__court=1_1__bench=lucknow__metadata.parquet")
    two.to_parquet(raw / "year=2024__court=1_1__bench=mumbai__metadata.parquet")
    manifest = build_slim(raw, tmp_path / "out")
    assert sorted(manifest["years"]) == ["2023", "2024"]
    assert manifest["years"]["2023"]["rows"] == 1
    assert len(manifest["years"]["2023"]["sha256"]) == 64
    back = pd.read_parquet(tmp_path / "out" / "slim_2023.parquet")
    assert back.iloc[0].bench == "lucknow" and "title" not in back.columns
    assert back.iloc[0].court_code == "1_1" and back.iloc[0].part_year == 2023

    from bail_auditor.awsdata.slim import pdf_key
    assert pdf_key(2023, "1_1", "lucknow", "court/cnrorders/lucknow/orders/X_1_2023-02-02.pdf") == "data/pdf/year=2023/court=1_1/bench=lucknow/X_1_2023-02-02.pdf"
    assert (tmp_path / "out" / "manifest.json").exists()
