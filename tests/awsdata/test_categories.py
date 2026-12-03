import pytest

from bail_auditor.awsdata.categories import CATEGORIES, crime_category, parse_sections


@pytest.mark.parametrize("sections,expected", [
    ("IPC:302;IPC:34", "Murder"),
    ("IPC:304", "Murder"),
    ("IPC:307;IPC:34;IPC:323", "Attempt to Murder"),
    ("IPC:302;IPC:307", "Murder"),                                   # most serious wins
    ("IPC:376;IPC:506", "Sexual Offense"),
    ("IPC:376D", "Sexual Offense"),
    ("IPC:354A;IPC:509", "Sexual Offense"),
    ("POCSO:6", "Sexual Offense"),
    ("IPC:363;IPC:366", "Kidnapping"),
    ("IPC:364A", "Kidnapping"),
    ("NDPS:20;NDPS:29", "Narcotics"),
    ("IPC:304B;IPC:498A", "Dowry or Domestic Violence"),
    ("IPC:498A;IPC:323;IPC:504", "Dowry or Domestic Violence"),
    ("IPC:384;IPC:506", "Extortion"),
    ("IPC:392;IPC:34", "Theft or Robbery"),
    ("IPC:379;IPC:411;IPC:413", "Theft or Robbery"),
    ("IPC:420;IPC:406;IPC:120B", "Fraud or Cheating"),
    ("IPC:467;IPC:468;IPC:471", "Fraud or Cheating"),
    ("IPC:323;IPC:324;IPC:504", "Hurt or Assault"),
    ("IPC:304A", "Others"),
    ("IPC:188", "Others"),
])
def test_category_by_most_serious_substantive_offence(sections, expected):
    assert crime_category(sections) == expected


@pytest.mark.parametrize("sections", ["", None, "BNS:318;BNS:61", "IPC:34", "IPC:120B;IPC:34", "IPC:149;IPC:201"])
def test_no_substantive_ipc_ndps_pocso_section_gives_no_category(sections):
    assert crime_category(sections) is None


def test_auxiliary_sections_never_define_the_offence():
    assert crime_category("IPC:120B;IPC:420") == "Fraud or Cheating"
    assert crime_category("IPC:34;IPC:323") == "Hurt or Assault"


def test_parse_sections_round_trip_and_categories_are_the_documented_set():
    assert parse_sections("IPC:302;NDPS:20") == [("IPC", "302"), ("NDPS", "20")]
    assert parse_sections("") == [] and parse_sections(None) == []
    assert set(CATEGORIES) == {
        "Murder", "Attempt to Murder", "Sexual Offense", "Kidnapping", "Narcotics", "Dowry or Domestic Violence",
        "Extortion", "Theft or Robbery", "Fraud or Cheating", "Hurt or Assault", "Others",
    }


@pytest.mark.parametrize("sections,expected", [
    ("IPC:376AB;IPC:506", "Sexual Offense"),
    ("IPC:376DA", "Sexual Offense"),
])
def test_two_letter_section_suffixes_are_categorised_not_crashing(sections, expected):
    assert crime_category(sections) == expected
