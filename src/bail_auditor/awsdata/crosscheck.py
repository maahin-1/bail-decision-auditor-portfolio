"""Automated cross-check of mapped outcome labels against the operative end of the order text.

This is NOT the hand check. It reads only clear operative sentences, makes no call when both a grant and a
denial signal appear, and reports agreement and coverage per court as counts. Order text is never stored
in any output.
"""
import re
from collections import defaultdict

TAIL_CHARS = 2500

_GRANT = re.compile(
    r"(application|petition|bail|prayer|appeal)[^.]{0,60}\b(is|are|stands?|be|hereby)\s+(hereby\s+)?(allowed|granted)\b"
    r"|\bbail\s+(is|be|stands?)\s+(hereby\s+)?granted\b"
    r"|\b(released|enlarged|admitted)\s+(on|to)\s+bail\b"
    r"|\bshall be released\b|\bbe released\b",
)
_DENY = re.compile(
    r"\b(is|are|stands?|be|hereby)\s+(hereby\s+)?(rejected|dismissed|refused)\b"
    r"|\bno (ground|merit|case)\b[^.]{0,60}\b(bail|grant)\b"
    r"|\bnot inclined to (grant|enlarge)\b|\bprayer\b[^.]{0,40}\b(rejected|declined|refused)\b",
)


def operative_label(text) -> str | None:
    """'granted' or 'denied' when the last part of the order says so unambiguously, else None."""
    if not isinstance(text, str) or not text.strip():
        return None
    tail = re.sub(r"\s+", " ", text[-TAIL_CHARS:]).lower()
    grant, deny = bool(_GRANT.search(tail)), bool(_DENY.search(tail))
    if grant == deny:
        return None
    return "granted" if grant else "denied"


def agreement(rows) -> dict:
    """rows: (court, mapped_label, operative_label_or_None). Per court counts and rates."""
    seen = defaultdict(lambda: {"sampled": 0, "called": 0, "agree": 0})
    for court, mapped, read in rows:
        bucket = seen[court]
        bucket["sampled"] += 1
        if read is not None:
            bucket["called"] += 1
            bucket["agree"] += int(read == mapped)
    return {
        court: {**b, "agreement": b["agree"] / b["called"] if b["called"] else None, "coverage": b["called"] / b["sampled"]}
        for court, b in seen.items()
    }
