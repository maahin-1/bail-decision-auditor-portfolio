import pytest

from bail_auditor.awsdata.features import offence_sections


def sections(text):
    return {(a, s) for a, s in offence_sections(text)}


@pytest.mark.parametrize("text,expected", [
    ("Crime No. 1 of 2020, under Section 306 IPC, Police Station Alpha", {("IPC", "306")}),
    ("under Sections 379, 411 and 413 IPC, P.S.- Beta City", {("IPC", "379"), ("IPC", "411"), ("IPC", "413")}),
    ("registered under section 302/34 of I .P.C., pending in the court of learned District Judge", {("IPC", "302"), ("IPC", "34")}),
    ("registered under Sections 341, 323, 324, 325, 307, 504/34 of the Indian Penal Code. Heard the parties.",
     {("IPC", "341"), ("IPC", "323"), ("IPC", "324"), ("IPC", "325"), ("IPC", "307"), ("IPC", "504"), ("IPC", "34")}),
    ("offences alleged are under Sections 20(b)(ii)(C)/25/29 of the N.D.P.S.Act. Consider", {("NDPS", "20"), ("NDPS", "25"), ("NDPS", "29")}),
    ("u/s 120-B, 420 IPC and u/s 8/20 of NDPS Act", {("IPC", "120B"), ("IPC", "420"), ("NDPS", "8"), ("NDPS", "20")}),
    ("offence punishable under Sections 376(2)(n) IPC and Section 6 of the POCSO Act", {("IPC", "376"), ("POCSO", "6")}),
    ("offence under Section 318(4), 61(2) of Bharatiya Nyaya Sanhita (BNS)", {("BNS", "318"), ("BNS", "61")}),
    ("U/Ss 498A, 323 I.P.C. and 3/4 D.P. Act", {("IPC", "498A"), ("IPC", "323")}),
])
def test_offence_sections_found_with_their_act(text, expected):
    assert sections(text) == expected


@pytest.mark.parametrize("text", [
    "an application under Section 439 of the Code of Criminal Procedure seeking interim bail",
    "application under Section 439 Cr.P.C. on behalf of the accused-petitioner",
    "Section 54-A of the Code of Criminal Procedure reads thus",
    "bail under Section 483 of the Bharatiya Nagarik Suraksha Sanhita (BNSS)",
    "the accused is behind bars since 19.05.2023",
    "",
    None,
])
def test_procedural_sections_and_missing_text_give_nothing(text):
    assert offence_sections(text) == []


def test_a_distant_act_name_does_not_pick_up_unrelated_numbers():
    text = "Section 439 Cr.P.C. was invoked in 2019. " + "x " * 120 + "The IPC is mentioned here."
    assert offence_sections(text) == []


def test_result_has_no_duplicates_and_keeps_first_seen_order():
    got = offence_sections("under Section 302 IPC ... later again under Section 302 IPC and 307 IPC")
    assert got == [("IPC", "302"), ("IPC", "307")]


@pytest.mark.parametrize("text,expected", [
    ("Sections 302, 307 read with Section 34 of IPC", {("IPC", "302"), ("IPC", "307"), ("IPC", "34")}),
    ("Section 302 r/w 34 IPC", {("IPC", "302"), ("IPC", "34")}),
    ("Sections 420, 468 and 471 r/w Section 120B IPC", {("IPC", "420"), ("IPC", "468"), ("IPC", "471"), ("IPC", "120B")}),
    ("Sections 143, 147, 148, 323, 324 r/w 149 IPC",
     {("IPC", "143"), ("IPC", "147"), ("IPC", "148"), ("IPC", "323"), ("IPC", "324"), ("IPC", "149")}),
    ("Crime registered under Section 439 Cr.P.C. r/w Sections 302, 34 IPC", {("IPC", "302"), ("IPC", "34")}),
    ("Sections 302 IPC read with Section 34 IPC", {("IPC", "302"), ("IPC", "34")}),
])
def test_an_auxiliary_section_joined_by_read_with_does_not_drop_the_main_offence(text, expected):
    assert sections(text) == expected


def test_two_letter_suffixes_and_short_ranges_are_read_in_full():
    assert sections("under Sections 376AB, 506 IPC") == {("IPC", "376AB"), ("IPC", "506")}
    assert sections("under Section 376DA IPC") == {("IPC", "376DA")}
    assert sections("under Sections 305 to 309 IPC") == {("IPC", n) for n in ("305", "306", "307", "308", "309")}


def test_a_long_range_keeps_only_its_two_ends():
    assert sections("under Sections 100 to 400 IPC") == {("IPC", "100"), ("IPC", "400")}


def test_ordinary_words_after_a_number_are_not_read_as_a_suffix():
    assert offence_sections("under Section 302 of the IPC") == [("IPC", "302")]
    assert offence_sections("Sections 302 to the IPC") == [("IPC", "302")]
