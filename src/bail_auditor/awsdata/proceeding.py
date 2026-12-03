"""Whether an order is a bail-cancellation proceeding: three states with the basis for each (spec 2026-11-12, section C).

Rule-based and NOT validated: `false` means only "no cancellation cue detected" in the heading of page 1. Proceeding types other
than cancellation (modifying or extending interim bail, suspension of sentence, surrender, appeals) are not detected.
Only the heading window is read: granting orders often say bail may be cancelled or that the State may seek cancellation.
"""
import re

HEADING_CHARS = 1500
MIN_HEADING_CHARS = 200
RULE_ID = "cancellation_heading_cue_v1"
STATES = ("true", "false", "unknown")
BASES = ("heading_cue", "heading_no_cue", "no_usable_heading")

_CUE = re.compile(
    r"cancel+(?:ation|ing|ed|s)?\s+(?:of\s+)?(?:the\s+)?(?:anticipatory\s+|regular\s+|interim\s+)?bail"
    r"|bail\s+cancel+ation"
    r"|(?:recall|vacat\w*)\s+(?:of\s+)?(?:the\s+)?(?:order\s+of\s+)?(?:anticipatory\s+)?bail"
    r"|\b439\s*\(\s*2\s*\)"
    r"|\b483\s*\(\s*3\s*\)",
    re.IGNORECASE,
)


def heading_window(page_one: str) -> str:
    return re.sub(r"\s+", " ", page_one or "").strip()[:HEADING_CHARS]


def cancellation_status(page_one: str | None) -> tuple[str, str]:
    """(state, basis) from the text of page 1. No text, or too little to see a heading, is unknown, never false."""
    window = heading_window(page_one or "")
    if len(window.replace(" ", "")) < MIN_HEADING_CHARS:
        return "unknown", "no_usable_heading"
    if _CUE.search(window):
        return "true", "heading_cue"
    return "false", "heading_no_cue"


def as_nullable_bool(state):
    """The audit frame's `bail_cancellation_case` value for a status: True, False or None (unknown). Anything else is an error."""
    if state == "true":
        return True
    if state == "false":
        return False
    if state == "unknown":
        return None
    raise ValueError(f"unknown cancellation state: {state!r}")
