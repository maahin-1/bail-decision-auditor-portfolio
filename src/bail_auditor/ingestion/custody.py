import re
from typing import Optional

import pandas as pd

_WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "a": 1, "an": 1,
}
_UNIT_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
_MAX_DAYS = 365 * 40

_NUM = r"(?P<n>\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|a|an)"
_UNIT = r"(?P<u>days?|weeks?|months?|years?)"
# Word-bounded so "imprisonment" (a sentence term, not time served) never matches.
_CUSTODY = (
    r"(?:in\s+(?:judicial\s+|police\s+|pre-trial\s+)?custody|incarcerat(?:ed|ion)|"
    r"in\s+(?:jail|prison)|behind\s+bars|under-?trial\s+detention|in\s+detention|"
    r"languish\w*|in\s+lock-?up)"
)
_QUALIFIER = (
    r"(?:\s+(?:of\s+)?(?:about|approximately|nearly|almost|around|over|more\s+than|"
    r"at\s+least|a\s+period\s+of|period\s+of))*"
)

_STATED_PATTERNS = [
    re.compile(rf"\b{_CUSTODY}[^.;\n]{{0,30}}?\bfor{_QUALIFIER}\s+{_NUM}[\s-]+{_UNIT}", re.I),
    re.compile(
        rf"\b(?:undergone|spent|served|suffered|completed)\s+{_QUALIFIER}\s*{_NUM}[\s-]+{_UNIT}"
        rf"[^.;\n]{{0,25}}?{_CUSTODY}",
        re.I,
    ),
    re.compile(
        rf"\b{_NUM}[\s-]+{_UNIT}\s+(?:in|of)\s+(?:judicial\s+|police\s+)?"
        r"(?:custody|incarceration|detention|jail)",
        re.I,
    ),
    re.compile(rf"\bincarceration\s+of{_QUALIFIER}\s+{_NUM}[\s-]+{_UNIT}", re.I),
]

_SINCE_PATTERN = re.compile(
    rf"{_CUSTODY}[^.;\n]{{0,30}}?\bsince\s+(?P<d>"
    r"\d{1,2}[./-]\d{1,2}[./-]\d{4}"
    r"|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+,?\s+\d{4}"
    r"|[A-Za-z]+\s+\d{1,2},?\s+\d{4}"
    r"|[A-Za-z]+\s+\d{4}"
    r"|\d{4})",
    re.I,
)


def _to_days(number: str, unit: str) -> int:
    key = number.lower()
    value = _WORD_NUMBERS[key] if key in _WORD_NUMBERS else float(number)
    return round(value * _UNIT_DAYS[unit.lower().rstrip("s")])


def _stated_days(text: str) -> Optional[int]:
    found = [
        _to_days(m.group("n"), m.group("u"))
        for pattern in _STATED_PATTERNS
        for m in pattern.finditer(text)
    ]
    return max(found) if found else None


def _since_days(text: str, judgment_date) -> Optional[int]:
    if judgment_date is None or pd.isna(judgment_date):
        return None
    judged = pd.to_datetime(judgment_date, errors="coerce")
    if pd.isna(judged):
        return None
    found = []
    for m in _SINCE_PATTERN.finditer(text):
        since = pd.to_datetime(m.group("d"), errors="coerce", dayfirst=True)
        if pd.isna(since):
            continue
        try:
            days = (judged - since).days
        except (OverflowError, ValueError):  # out-of-range date from OCR text
            continue
        if 0 < days <= _MAX_DAYS:
            found.append(days)
    return max(found) if found else None


def extract_custody_days(text: str, judgment_date=None) -> Optional[int]:
    """Custody already served at the time of the bail decision, in days.

    Returns None when the text does not state it. A stated duration ("in custody
    for two years") wins over a "in custody since <date>" anchor, which is only
    resolved when judgment_date is known. Multiple stated durations take the
    longest (cumulative custody). Sentence terms ("sentenced to imprisonment for
    three years") are deliberately not matched.

    Most judgments state no duration, and granted cases state one far more often
    than rejected ones, so callers must not treat absence as zero custody.
    """
    text = text or ""
    stated = _stated_days(text)
    if stated is not None and 0 < stated <= _MAX_DAYS:
        return stated
    return _since_days(text, judgment_date)
