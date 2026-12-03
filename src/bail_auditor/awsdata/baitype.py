"""Bail type from the order text, for courts whose case-type prefix mixes regular and anticipatory bail.

Rule fixed 2026-10-27 (spec amendment) before it was applied to any Kerala order. Only a one-sided marker gives a
type; both markers or neither give None (unknown), which callers leave out rather than guess.
"""
import re

_ANTICIPATORY = re.compile(
    r"anticipatory"
    r"|\b(?:section|sec\.?|s\.)\s*438(?!\d)"
    r"|\b438(?!\d)\s{0,20}(?:of\s+)?(?:the\s+)?cr\.?\s*p\.?\s*c"
    r"|\b(?:section|sec\.?|s\.)\s*482\s*(?:of\s+)?(?:the\s+)?(?:bnss|bharatiya\s+nagarik)",
    re.I,
)
_REGULAR = re.compile(
    r"\b(?:section|sec\.?|s\.)\s*439(?!\d)"
    r"|\b439(?!\d)\s{0,20}(?:of\s+)?(?:the\s+)?cr\.?\s*p\.?\s*c"
    r"|\b(?:section|sec\.?|s\.)\s*483\s*(?:of\s+)?(?:the\s+)?(?:bnss|bharatiya\s+nagarik)",
    re.I,
)


def _markers(text) -> tuple[bool, bool] | None:
    if not isinstance(text, str) or not text.strip():
        return None
    plain = re.sub(r"\s+", " ", text)
    return bool(_ANTICIPATORY.search(plain)), bool(_REGULAR.search(plain))


def text_bail_type(text) -> str | None:
    """Rule A (strict): a type only when exactly one kind of marker appears."""
    found = _markers(text)
    if found is None or found[0] == found[1]:
        return None
    return "anticipatory" if found[0] else "regular"


def lenient_bail_type(text) -> str | None:
    """Rule B (lenient, fixed 2026-10-27): no anticipatory marker means regular; both markers mean unknown."""
    found = _markers(text)
    if found is None or (found[0] and found[1]):
        return None
    return "anticipatory" if found[0] else "regular"
