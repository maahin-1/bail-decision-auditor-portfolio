import time

from bail_auditor.modeling.sections import mask_section_mentions, section_keys


def test_mask_section_mentions_removes_numbers_and_act_names():
    text = "Charged under Sections 302, 34 IPC and u/s 420. The accused fled."
    masked = mask_section_mentions(text)
    for gone in ("302", "34", "IPC", "420", "Sections"):
        assert gone not in masked
    assert "Charged under" in masked
    assert "The accused fled." in masked


def test_mask_section_mentions_handles_none_and_nan():
    assert mask_section_mentions(None) == ""
    assert mask_section_mentions(float("nan")) == ""


def test_mask_section_mentions_is_linear_on_long_number_runs():
    text = "sections " + " ".join(["193"] * 3000) + " and requires the court"
    start = time.perf_counter()
    mask_section_mentions(text)
    assert time.perf_counter() - start < 2.0


import pytest


@pytest.mark.parametrize(
    "text, gone",
    [
        ("He was charged under Section 302 read with 34 IPC today.", ["302", "34", "IPC"]),
        ("He was charged under Sections 302 r/w 149 today.", ["302", "149"]),
        ("He was charged under Sections 120B, 302, and 201 today.", ["120B", "302", "201"]),
        ("He was charged under Sections 302 and 201 today.", ["302", "201"]),
        ("He was charged under Sections 302 & 34 today.", ["302", "34"]),
        ("He was charged under S. 302 IPC today.", ["302", "IPC"]),
        ("He was charged under s.302 today.", ["302"]),
        ("He was charged under u/s.302 today.", ["302"]),
        ("He was charged under u/s 302 today.", ["302"]),
        ("He was charged under Sections 302,120-B today.", ["302", "120", "-B"]),
        ("He was charged under Section 120-A today.", ["120", "-A"]),
        ("He was charged under section 20(b)(ii)(C) today.", ["20", "(b)", "(ii)", "(C)"]),
        ("He was charged under Section 25(1)(AA) today.", ["25", "(1)", "(AA)"]),
        ("He was charged under Indian Penal Code section 302 today.", ["Indian", "Penal", "Code", "302"]),
        ("He was charged under Code of Criminal Procedure today.", ["Criminal", "Procedure", "Code"]),
        ("He was charged under Cr.P.C. today.", ["Cr.P.C"]),
        ("He was charged under the NDPS Act today.", ["NDPS", "Act"]),
        ("He was charged under the POCSO Act today.", ["POCSO", "Act"]),
    ],
)
def test_mask_section_mentions_removes_all_parts(text, gone):
    masked = mask_section_mentions(text)
    for token in gone:
        assert token not in masked, (token, masked)
    assert masked.startswith("He was charged under")
    assert masked.endswith("today.")


def test_mask_section_mentions_keeps_non_section_numbers():
    text = "The accused was arrested on 12 March 2019 with 3 co-accused."
    assert mask_section_mentions(text) == text


@pytest.mark.parametrize(
    "unit",
    ["302, ", "302 and ", "302 r/w ", "302 read with ", "302/", "302 & "],
)
def test_mask_section_mentions_is_linear_on_separated_runs(unit):
    text = "section " + unit * (50000 // len(unit)) + "34 and the court"
    start = time.perf_counter()
    masked = mask_section_mentions(text)
    assert time.perf_counter() - start < 2.0
    assert "302" not in masked


def test_mask_section_mentions_is_linear_on_long_digit_string():
    text = "section " + "1" * 50000 + " and the court"
    start = time.perf_counter()
    mask_section_mentions(text)
    assert time.perf_counter() - start < 2.0


def test_mask_section_mentions_is_linear_on_repeated_prefix():
    text = "u/s " * 12500
    start = time.perf_counter()
    mask_section_mentions(text)
    assert time.perf_counter() - start < 2.0


def test_mask_section_mentions_is_linear_on_unclosed_parentheses():
    text = "section 20" + "(b" * 25000
    start = time.perf_counter()
    mask_section_mentions(text)
    assert time.perf_counter() - start < 2.0


def test_section_keys_for_both_source_formats():
    assert section_keys("302 IPC;34 IPC") == frozenset({"302", "34"})
    assert section_keys("302;120B") == frozenset({"302", "120B"})


def test_section_keys_drop_procedural_and_special_law_sections():
    assert section_keys("439 CrPC;302 IPC;20 NDPS Act") == frozenset({"302"})


def test_section_keys_normalise_case_and_punctuation():
    assert section_keys("120b;420(b)") == frozenset({"120B", "420B"})


def test_section_keys_missing_values():
    assert section_keys("") == frozenset()
    assert section_keys(float("nan")) == frozenset()
    assert section_keys(None) == frozenset()
