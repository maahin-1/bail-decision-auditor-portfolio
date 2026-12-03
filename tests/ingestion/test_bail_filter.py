import time

from bail_auditor.ingestion.bail_filter import is_bail_relevant, extract_sections


def test_is_bail_relevant_detects_bail_language():
    text = "The accused filed an application under Section 439 CrPC seeking regular bail."
    assert is_bail_relevant(text) is True


def test_is_bail_relevant_rejects_unrelated_text():
    text = "This is a civil dispute regarding property partition between two brothers."
    assert is_bail_relevant(text) is False


def test_extract_sections_finds_ipc_sections():
    text = "The accused was charged under Sections 302, 34 IPC for the offence."
    assert extract_sections(text) == ["302 IPC", "34 IPC"]


def test_extract_sections_returns_empty_list_when_no_sections_present():
    assert extract_sections("No statutory sections mentioned here.") == []


def test_extract_sections_handles_and_separator_and_of_the_act():
    assert extract_sections("under Sections 302 and 34 of the Indian Penal Code") == [
        "302 IPC",
        "34 IPC",
    ]
    assert extract_sections("a petition under Section 438 of the CrPC") == ["438 CrPC"]


def test_extract_sections_does_not_backtrack_catastrophically_on_number_runs():
    # Real ILDC row (index 5683): a long run of section numbers with no Act name
    # after it. The original pattern split each multi-digit number many ways and
    # ran for hours.
    text = (
        "sections 193 194\n195 196 199 200 205 206 207 208 209 210 211 and\n"
        "228 and requires the complaint in writing of the court before"
    )
    start = time.perf_counter()
    assert extract_sections(text) == []
    assert time.perf_counter() - start < 2.0
