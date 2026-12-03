"""Extraction status of one order PDF, and the reconciled counts (spec 2026-11-12, section A).

Statuses, in order of precedence: download_missing, pdf_unreadable, no_text, processing_error, readable_no_section, parsed.
`readable_no_section` is a result, not a failure: the order was read and names no supported offence section.
"""
import hashlib
import inspect
from pathlib import Path

import pandas as pd

from . import features as features_module
from .features import offence_sections
from .pdfs import read_pdf
from .proceeding import cancellation_status

HEAD_PAGES = 3
STATUSES = ("download_missing", "pdf_unreadable", "no_text", "processing_error", "readable_no_section", "parsed")
SECTION_PARSER_ID = "parser2"
KEYS = ["cnr", "decided", "bench"]


def parser_source_hash() -> str:
    """Hash of the section reader's source file, so a status table names the reader that produced it."""
    return hashlib.sha256(Path(inspect.getsourcefile(features_module)).read_bytes()).hexdigest()


def read_order(path) -> dict:
    """One order's extraction status, recomputed sections and cancellation state. Never raises; no text is kept."""
    out = {"extraction_status": "processing_error", "n_pages": 0, "head_chars": 0, "sections_new": None,
           "cancellation_status": "unknown", "cancellation_basis": "no_usable_heading"}
    try:
        got = read_pdf(Path(path))
        if got.state == "missing":
            out["extraction_status"] = "download_missing"
            return out
        if got.state == "unreadable":
            out["extraction_status"] = "pdf_unreadable"
            return out
        head = got.pages[:HEAD_PAGES]
        out["n_pages"] = len(got.pages)
        out["head_chars"] = sum(len("".join(page.split())) for page in head)
        if out["head_chars"] == 0:
            out["extraction_status"] = "no_text"
            out["sections_new"] = ""            # the file was reread; with no text the reader finds no section
            return out
        pairs = offence_sections("\n".join(head))
        out["sections_new"] = ";".join(f"{act}:{num}" for act, num in pairs)
        out["cancellation_status"], out["cancellation_basis"] = cancellation_status(head[0])
        out["extraction_status"] = "parsed" if pairs else "readable_no_section"
    except Exception:
        out["extraction_status"] = "processing_error"
        out["sections_new"] = None
    return out


def apply_status(table: pd.DataFrame, status: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Attach the status columns to a features table, keeping every row. Returns (table, reconciled counts).

    `status` has KEYS and: extraction_status, sections_new, cancellation_status, cancellation_basis. An order with no status
    row is an error. `section_parser` is "parser2" where the reread produced sections and "earlier" where the retained value
    is a fallback; `sections_mismatch` marks reread orders whose recomputed sections differ from the table's.
    """
    if status.duplicated(KEYS).any():
        raise ValueError("the status table has more than one row for an order key")
    cols = KEYS + ["extraction_status", "sections_new", "cancellation_status", "cancellation_basis"]
    merged = table.merge(status[cols], on=KEYS, how="left")
    if len(merged) != len(table):
        raise ValueError(f"the join changed the number of orders ({len(table)} to {len(merged)})")
    if merged["extraction_status"].isna().any():
        raise ValueError(f"{int(merged['extraction_status'].isna().sum())} orders have no status row")
    no_text = merged["extraction_status"] == "no_text"      # the file opened and was reread; the reader found nothing because there is no text
    new_sections = merged["sections_new"].where(~no_text | merged["sections_new"].notna(), "")
    reread = new_sections.notna()
    current = merged["sections"].fillna("")
    mismatch = reread & (new_sections.fillna("") != current)
    out = merged.drop(columns=["sections_new"]).assign(
        section_parser=reread.map({True: SECTION_PARSER_ID, False: "earlier"}),
        reread_status=reread.map({True: "reread", False: "reread_failed"}),
        sections_mismatch=mismatch,
    )
    return out, status_funnel(out)


def status_funnel(table: pd.DataFrame) -> dict:
    """Per-court counts by extraction status and by cancellation state. Raises if the counts do not sum to the rows."""
    funnel = {}
    for court, part in table.groupby("court"):
        counts = part["extraction_status"].value_counts()
        unknown = set(counts.index) - set(STATUSES)
        by_status = {s: int(counts.get(s, 0)) for s in STATUSES}
        cancel = part["cancellation_status"].value_counts()
        by_cancel = {s: int(cancel.get(s, 0)) for s in ("true", "false", "unknown")}
        if unknown or sum(by_status.values()) != len(part) or sum(by_cancel.values()) != len(part):
            raise ValueError(f"status accounting broken for {court}: unknown={sorted(unknown)}")
        funnel[str(court)] = {"orders": int(len(part)), "extraction": by_status, "cancellation": by_cancel,
                              "reread_failed": int((part["reread_status"] == "reread_failed").sum()),
                              "sections_mismatch": int(part["sections_mismatch"].sum())}
    return funnel
