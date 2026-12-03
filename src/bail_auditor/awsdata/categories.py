"""Crime category of a bail order from the offence sections it names.

Rule frozen 2026-10-20 before any v2 audit result. The most serious category present wins, in the order
of CATEGORIES. Auxiliary IPC sections (abetment, conspiracy, common intention, ...) never define the
offence, the same list the Phase 3 audit uses. Orders naming only BNS sections, only auxiliary sections,
or no section get no category; they are counted, not guessed.
"""
import re

from bail_auditor.audit.ipc import AUXILIARY

# Most serious first. "Others" is any other substantive IPC section.
CATEGORIES = (
    "Murder", "Attempt to Murder", "Sexual Offense", "Kidnapping", "Narcotics", "Dowry or Domestic Violence",
    "Extortion", "Theft or Robbery", "Fraud or Cheating", "Hurt or Assault", "Others",
)

_SECTION = re.compile(r"^(\d+)([A-Z]{0,2})$")


def parse_sections(cell) -> list[tuple[str, str]]:
    """Inverse of the 'IPC:302;NDPS:20' cell written by the feature pass."""
    if not isinstance(cell, str) or not cell:
        return []
    return [tuple(part.split(":", 1)) for part in cell.split(";") if ":" in part]


def _ipc_category(base: str) -> str:
    number, suffix = int(_SECTION.match(base).group(1)), _SECTION.match(base).group(2)
    if number in (302, 303) or (number == 304 and not suffix):
        return "Murder"
    if number == 307:
        return "Attempt to Murder"
    if number in (354, 375, 376, 377, 509):
        return "Sexual Offense"
    if 363 <= number <= 369:
        return "Kidnapping"
    if (number == 304 and suffix == "B") or (number == 498 and suffix == "A"):
        return "Dowry or Domestic Violence"
    if 383 <= number <= 389:
        return "Extortion"
    if 378 <= number <= 382 or 390 <= number <= 402 or 410 <= number <= 414:
        return "Theft or Robbery"
    if 403 <= number <= 409 or 415 <= number <= 420 or 463 <= number <= 477:
        return "Fraud or Cheating"
    if 319 <= number <= 338:
        return "Hurt or Assault"
    return "Others"


def crime_category(cell) -> str | None:
    found = set()
    for act, section in parse_sections(cell):
        if act == "NDPS":
            found.add("Narcotics")
        elif act == "POCSO":
            found.add("Sexual Offense")
        elif act == "IPC":
            if _SECTION.match(section) and section not in AUXILIARY:
                found.add(_ipc_category(section))
    for category in CATEGORIES:
        if category in found:
            return category
    return None
