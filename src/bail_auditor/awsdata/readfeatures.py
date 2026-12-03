"""Read structured features (offence sections, custody days, text length) from one order PDF. No text is kept."""
from pathlib import Path

from .features import offence_sections
from .pdfs import pdf_pages
from ..ingestion.custody import extract_custody_days

HEAD_PAGES, TEXT_PAGES = 3, 8


def read_features(args):
    """args = (pdf path, decided date). One unreadable order is reported as failed, never raised."""
    path, decided = args
    try:
        pages = pdf_pages(Path(path))
        head = "\n".join(pages[:HEAD_PAGES])
        body = "\n".join(pages[:TEXT_PAGES])
        pairs = offence_sections(head)
        custody = extract_custody_days(body, decided)
    except Exception:
        return {"n_pages": 0, "n_chars": 0, "sections": "", "custody_days": None, "failed": True}
    return {
        "n_pages": len(pages),
        "n_chars": len(body),
        "sections": ";".join(f"{act}:{num}" for act, num in pairs),
        "custody_days": custody,
        "failed": False,
    }
