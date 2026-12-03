import pandas as pd
import pytest
from pypdf import PdfWriter

from bail_auditor.awsdata import extraction
from bail_auditor.awsdata.extraction import KEYS, STATUSES, apply_status, read_order, status_funnel
from bail_auditor.awsdata.pdfs import PdfRead, read_pdf

HEADING = "IN THE HIGH COURT. Criminal Misc. Bail Application No. 12 of 2021. " + "Applicant versus State of U.P. " * 12


def _blank_pdf(path, pages):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    with open(path, "wb") as handle:
        writer.write(handle)


def test_read_pdf_says_which_failure(tmp_path):
    assert read_pdf(tmp_path / "none.pdf").state == "missing"
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf at all")
    assert read_pdf(bad).state == "unreadable"
    empty = tmp_path / "zero.pdf"
    _blank_pdf(empty, 0)
    assert read_pdf(empty).state == "unreadable"          # zero pages is not a readable order
    blank = tmp_path / "blank.pdf"
    _blank_pdf(blank, 2)
    got = read_pdf(blank)
    assert got.state == "ok" and got.pages == ["", ""]    # scanned: readable file, no text


def test_statuses_for_the_five_fixtures(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"junk")
    blank = tmp_path / "blank.pdf"
    _blank_pdf(blank, 3)
    assert read_order(tmp_path / "gone.pdf")["extraction_status"] == "download_missing"
    assert read_order(bad)["extraction_status"] == "pdf_unreadable"
    scanned = read_order(blank)
    assert scanned["extraction_status"] == "no_text" and scanned["cancellation_status"] == "unknown" and scanned["sections_new"] == ""


def _patched(monkeypatch, pages):
    monkeypatch.setattr(extraction, "read_pdf", lambda path: PdfRead("ok", pages))


def test_readable_with_no_section_is_a_result_not_a_failure(monkeypatch):
    _patched(monkeypatch, [HEADING, "The petitioner is on bail. The application is allowed."])
    got = read_order("x.pdf")
    assert got["extraction_status"] == "readable_no_section" and got["sections_new"] == ""
    assert got["cancellation_status"] == "false"


def test_valid_sections_are_parsed(monkeypatch):
    _patched(monkeypatch, [HEADING + " Offence under Sections 302, 307 IPC.", ""])
    got = read_order("x.pdf")
    assert got["extraction_status"] == "parsed" and got["sections_new"] == "IPC:302;IPC:307"


def test_an_error_in_the_reader_is_a_processing_error_not_a_crash(monkeypatch):
    def boom(path):
        raise RuntimeError("x")
    monkeypatch.setattr(extraction, "read_pdf", boom)
    got = read_order("x.pdf")
    assert got["extraction_status"] == "processing_error" and got["sections_new"] is None


def test_whitespace_only_pages_count_as_no_text(monkeypatch):
    _patched(monkeypatch, ["  \n\n ", "\n", ""])
    assert read_order("x.pdf")["extraction_status"] == "no_text"


def _table():
    return pd.DataFrame({
        "cnr": ["a", "b", "c", "d"], "decided": pd.to_datetime(["2021-01-01"] * 4), "bench": ["x"] * 4,
        "court": ["C1", "C1", "C2", "C2"], "sections": ["IPC:302", "", "IPC:420", ""],
    })


def _status(rows):
    return pd.DataFrame(rows, columns=KEYS + ["extraction_status", "sections_new", "cancellation_status", "cancellation_basis"])


def test_apply_status_keeps_every_row_and_labels_the_fallback():
    d = pd.Timestamp("2021-01-01")
    status = _status([
        ("a", d, "x", "parsed", "IPC:302", "false", "heading_no_cue"),
        ("b", d, "x", "pdf_unreadable", None, "unknown", "no_usable_heading"),   # reread failed: keeps the retained value
        ("c", d, "x", "parsed", "IPC:420", "true", "heading_cue"),
        ("d", d, "x", "no_text", None, "unknown", "no_usable_heading"),
    ])
    out, funnel = apply_status(_table(), status)
    assert len(out) == 4
    # an unreadable file keeps the earlier reader's value (fallback); a file with no text WAS reread, and has no section
    assert list(out["section_parser"]) == ["parser2", "earlier", "parser2", "parser2"]
    assert list(out["reread_status"]) == ["reread", "reread_failed", "reread", "reread"]
    assert funnel["C1"]["extraction"]["parsed"] == 1 and funnel["C1"]["extraction"]["pdf_unreadable"] == 1 and funnel["C1"]["reread_failed"] == 1
    assert funnel["C2"]["reread_failed"] == 0 and not out["sections_mismatch"].any()
    assert funnel["C2"]["cancellation"] == {"true": 1, "false": 0, "unknown": 1}
    assert sum(sum(v["extraction"].values()) for v in funnel.values()) == 4


def test_a_reread_that_disagrees_with_the_table_is_counted():
    d = pd.Timestamp("2021-01-01")
    status = _status([
        ("a", d, "x", "parsed", "IPC:304", "false", "heading_no_cue"),            # table says IPC:302
        ("b", d, "x", "readable_no_section", "", "false", "heading_no_cue"),
        ("c", d, "x", "parsed", "IPC:420", "false", "heading_no_cue"),
        ("d", d, "x", "readable_no_section", "", "false", "heading_no_cue"),
    ])
    out, funnel = apply_status(_table(), status)
    assert int(out["sections_mismatch"].sum()) == 1 and funnel["C1"]["sections_mismatch"] == 1


def test_a_missing_status_row_is_an_error_not_a_default():
    d = pd.Timestamp("2021-01-01")
    status = _status([("a", d, "x", "parsed", "IPC:302", "false", "heading_no_cue")])
    with pytest.raises(ValueError, match="no status row"):
        apply_status(_table(), status)


def test_duplicate_status_keys_are_refused():
    d = pd.Timestamp("2021-01-01")
    row = ("a", d, "x", "parsed", "IPC:302", "false", "heading_no_cue")
    with pytest.raises(ValueError, match="more than one row"):
        apply_status(_table(), _status([row, row]))


def test_funnel_rejects_an_unknown_status():
    table = _table().assign(extraction_status="weird", cancellation_status="false", reread_status="reread", sections_mismatch=False)
    with pytest.raises(ValueError, match="accounting broken"):
        status_funnel(table)


def test_the_status_list_is_the_documented_one():
    assert STATUSES == ("download_missing", "pdf_unreadable", "no_text", "processing_error", "readable_no_section", "parsed")
