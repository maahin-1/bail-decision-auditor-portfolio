"""Offence sections stated in a bail order, with the Act each belongs to.

Only substantive Acts are read (IPC, BNS, NDPS, POCSO). Procedural sections (439 or 438 CrPC, BNSS) are
never returned. A section list counts only when it sits directly before the Act name, so numbers elsewhere
in the order are not picked up. Order text is read and discarded; only (Act, section) pairs leave here.
"""
import re

_ACTS = [
    ("IPC", r"(?<![A-Za-z])I\s?\.?\s?P\s?\.?\s?C\b|Indian\s+Penal\s+Code"),
    ("NDPS", r"(?<![A-Za-z])N\s?\.?\s?D\s?\.?\s?P\s?\.?\s?S\b|Narcotic\s+Drugs\s+and\s+Psychotropic"),
    ("POCSO", r"(?<![A-Za-z])P\.?O\.?C\.?S\.?O\b|Protection\s+of\s+Children\s+from\s+Sexual\s+Offences"),
    ("BNS", r"(?<![A-Za-z])B\.?N\.?S\b(?!\.?S)|Bharatiya\s+Nyaya\s+Sanhita"),
]
_ACT = re.compile("|".join(f"(?P<{name}>{pattern})" for name, pattern in _ACTS), re.IGNORECASE)
_KEYWORD = re.compile(r"\bsections?\b|\bsecs?\.|\bu/ss?\b\.?|\bss\.", re.IGNORECASE)
_TOKEN = re.compile(r"(\d{1,3})(?:(?i:(AB|DA|DB))\b|\s?-?\s?([A-Za-z])\b)?(?:\([A-Za-z0-9]{1,4}\))*")
_FILLER = re.compile(r"\b(and|of|the|to)\b|[\s,/&.\-()]", re.IGNORECASE)
_CONNECTOR = re.compile(r"\b(?:r\s?/\s?w|r\.\s?w\.|read\s+with|along\s?with)\b", re.IGNORECASE)
_RANGE = re.compile(r"\b(\d{1,3})\s+to\s+(\d{1,3})\b", re.IGNORECASE)
_MAX_RANGE = 10    # "305 to 309" is read as every section in between; a longer span keeps only its two ends
_WINDOW = 160


def _clean(segment: str) -> str | None:
    """The segment as a plain list of section tokens, or None if anything else sits in it.

    "read with" / "r/w" and a repeated "Section" keyword only join two lists ("Sections 302, 307 read with
    Section 34"); a short "N to M" range is expanded.
    """
    segment = _KEYWORD.sub(",", _CONNECTOR.sub(",", segment))
    segment = _RANGE.sub(lambda m: ", ".join(str(n) for n in range(int(m[1]), int(m[2]) + 1))
                         if 0 < int(m[2]) - int(m[1]) <= _MAX_RANGE else m[0], segment)
    if not _TOKEN.search(segment) or _FILLER.sub("", _TOKEN.sub("", segment)):
        return None
    return segment


def offence_sections(text) -> list[tuple[str, str]]:
    if not isinstance(text, str) or not text:
        return []
    found: list[tuple[str, str]] = []
    previous_end = -1  # end of the last Act mention that carried a valid section list
    for act in _ACT.finditer(text):
        name = act.lastgroup
        start = max(0, act.start() - _WINDOW)
        window = text[start:act.start()]
        segment = None
        for keyword in _KEYWORD.finditer(window):
            # the longest list that reaches back to a keyword and holds nothing but section numbers
            if previous_end > start + keyword.end():
                segment = _clean(text[previous_end:act.start()])      # "302 IPC and 307 IPC": list continues after the earlier Act
            else:
                segment = _clean(window[keyword.end():])
            if segment is not None:
                break
        if segment is None and previous_end >= start:
            segment = _clean(text[previous_end:act.start()])
        if segment is None:
            continue
        for number, long_suffix, short_suffix in _TOKEN.findall(segment):
            pair = (name, number + (long_suffix or short_suffix).upper())
            if pair not in found:
                found.append(pair)
        previous_end = act.end()
    return found
