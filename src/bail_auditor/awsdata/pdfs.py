import logging
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from bail_auditor.awsdata.listing import BASE

log = logging.getLogger(__name__)


def download_pdf(key: str, target: Path, tries: int = 3, wait: float = 2.0) -> Path:
    """Fetch one order PDF into target if not already there. A failed download leaves nothing behind.

    A transient failure (timeout, throttling, server error) is retried with a growing wait; a missing file
    (404 or 403) is not. The final failure is logged with the key.
    """
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(f"{BASE}/{urllib.parse.quote(key, safe='/=')}", timeout=60) as response, open(part, "wb") as out:
                shutil.copyfileobj(response, out)
            part.replace(target)
            return target
        except Exception as error:
            gone = isinstance(error, urllib.error.HTTPError) and error.code in (403, 404)
            if gone or attempt == tries:
                log.warning("download failed after %d attempt(s): %s (%s)", attempt, key, type(error).__name__)
                break
            time.sleep(wait * attempt)
        finally:
            part.unlink(missing_ok=True)
    return target


def pdf_pages(path: Path) -> list[str]:
    """Text of every page; an unreadable or scanned file gives an empty list or empty strings."""
    from pypdf import PdfReader
    try:
        return [(page.extract_text() or "") for page in PdfReader(str(path)).pages]
    except Exception:
        return []


class PdfRead:
    """Outcome of opening one cached PDF. `state` is "missing", "unreadable" or "ok"; pages are empty unless ok."""
    __slots__ = ("state", "pages")

    def __init__(self, state: str, pages: list[str]):
        self.state, self.pages = state, pages


def read_pdf(path: Path) -> PdfRead:
    """Open a cached PDF and say what happened, instead of folding every failure into an empty list.

    "missing": no file. "unreadable": the reader raised, or the file has zero pages. "ok": at least one page; a page
    with no extractable text comes back as an empty string (a scanned page), which is a different thing from unreadable.
    """
    from pypdf import PdfReader
    path = Path(path)
    if not path.is_file():
        return PdfRead("missing", [])
    try:
        pages = [(page.extract_text() or "") for page in PdfReader(str(path)).pages]
    except Exception:
        return PdfRead("unreadable", [])
    return PdfRead("ok", pages) if pages else PdfRead("unreadable", [])


def pdf_edges(path: Path, first: int = 2, last: int = 2) -> str:
    """Text of the first and last pages only (cheaper than reading every page), joined in page order."""
    from pypdf import PdfReader
    try:
        pages = PdfReader(str(path)).pages
        keep = sorted(set(range(min(first, len(pages)))) | set(range(max(0, len(pages) - last), len(pages))))
        return "\n".join((pages[i].extract_text() or "") for i in keep)
    except Exception:
        return ""
