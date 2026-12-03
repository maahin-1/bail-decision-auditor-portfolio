"""Which case-type prefixes are bail matters, court by court.

Derived from a probe of 2023 metadata (recorded 2026-10-18); not yet hand-verified. Only prefixes that
mean bail by themselves are listed (Tier A). Mixed criminal-misc codes (Punjab and Haryana CRM-M, Madhya
Pradesh MCRC, Patna CR. MISC., Madras CRL OP, Telangana CRLP, ...) hold bail beside quashing and other
applications and are deliberately absent: an unlisted pair is never bail. Matching uses the prefix only,
never party text.
"""
import re

REGULAR, ANTICIPATORY, UNSPECIFIED = "regular", "anticipatory", "unspecified"

_TABLE: dict[str, dict[str, str]] = {
    "allahabad high court": {"bail": REGULAR, "bailc": REGULAR, "abail": ANTICIPATORY, "abailc": ANTICIPATORY},
    "bombay high court": {"ba": REGULAR, "aba": ANTICIPATORY},
    "high court of kerala": {"bail appl.": REGULAR, "bail appl": REGULAR},
    "orissa high court": {"blapl": REGULAR, "ablapl": ANTICIPATORY},
    "high court of jharkhand": {"b.a.": REGULAR, "a.b.a.": ANTICIPATORY},
    "gauhati high court": {"bail appln.": REGULAR, "ab": ANTICIPATORY},
    "high court of rajasthan": {"crlmb": UNSPECIFIED},
    "high court of uttarakhand": {"ba1": REGULAR, "ba2": REGULAR, "aba": ANTICIPATORY},
    "high court of himachal pradesh": {"crmpm": REGULAR},
    "high court of delhi": {"bail appln.": UNSPECIFIED},
    "high court of jammu and kashmir": {"bail app": REGULAR},
    "high court of manipur": {"bail appln.": REGULAR, "mc(bail appln.)": REGULAR},
    "high court of meghalaya": {"ba": REGULAR, "ab": ANTICIPATORY},
    "high court of tripura": {"ba": REGULAR},
}


def _norm(text) -> str:
    return re.sub(r"\s+", " ", str(text)).strip().lower() if isinstance(text, str) else ""


def bail_type(court, prefix) -> str | None:
    """'regular', 'anticipatory' or 'unspecified' for a listed bail prefix, else None."""
    return _TABLE.get(_norm(court), {}).get(_norm(prefix))


def is_bail(court, prefix) -> bool:
    return bail_type(court, prefix) is not None
