import re

import pandas as pd

# Masked before representing cases so the quality check measures whether FACTS
# recover the legal category, not whether the text literally names it.
#
# Regex safety: every separator between numbers is mandatory and starts with a
# distinct token (comma/slash/ampersand, "and", "read with", "r/w"); the suffix
# of a number is a single optional "-X"/"X" or a run of "(..)" groups. There are
# no nested unbounded quantifiers over overlapping alternatives, so matching is
# linear (see the timing tests).
_NUMBER = r"\d+(?:[A-Za-z]|-[A-Za-z](?![A-Za-z]))?(?:\([0-9A-Za-z]{1,4}\))*"
_SEPARATOR = r"(?:\s*[,/&]\s*(?:and\s+)?|\s+and\s+|\s+read\s+with\s+|\s+r/w\s+)"
_PREFIX = r"\b(?:sections?|secs?\.?|u/s\.?|ss?\.)\s*"
_ACTS = (
    r"\b(?:Indian\s+Penal\s+Code|(?:Code\s+of\s+)?Criminal\s+Procedure(?:\s+Code)?"
    r"|IPC|CrPC|(?:NDPS|POCSO)(?:\s+Act)?)\b"
    r"|\bCr\.\s?P\.\s?C\.?"
)
SECTION_MENTION_PATTERN = re.compile(
    rf"{_PREFIX}{_NUMBER}(?:{_SEPARATOR}{_NUMBER})*|{_ACTS}",
    re.IGNORECASE,
)

# Procedural (CrPC) and special-law sections are not offense categories.
_KEPT_ACTS = {"", "IPC"}


def mask_section_mentions(text) -> str:
    if text is None or (not isinstance(text, str) and pd.isna(text)):
        return ""
    masked = SECTION_MENTION_PATTERN.sub(" ", text)
    return re.sub(r"\s+", " ", masked).strip()


def section_keys(offense_sections) -> frozenset:
    """Offense-section keys from the unified CSV's ';'-joined field.

    ILDC entries look like "302 IPC", Bail1200 entries like "302" (no act).
    Only IPC / act-less sections are kept, as upper-case alphanumerics.
    Bail1200 entries carry no act, so some special-law sections (for example Arms Act /
    UAPA) are keyed as if IPC, and sub-sections like "506(2)" become keys such as "5062".
    """
    if offense_sections is None or (not isinstance(offense_sections, str) and pd.isna(offense_sections)):
        return frozenset()
    keys = set()
    for token in str(offense_sections).split(";"):
        parts = token.strip().split()
        if not parts:
            continue
        act = " ".join(parts[1:]).upper()
        key = re.sub(r"[^0-9A-Z]", "", parts[0].upper())
        if key and act in _KEPT_ACTS:
            keys.add(key)
    return frozenset(keys)
