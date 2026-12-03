"""Recover an outcome for orders whose court-typed wording does not say who won ("Disposed Off" and similar).

Rule fixed 2026-10-25 (spec amendment), before any recovered label was produced and not tuned on this pool: read the
operative end of the order with the cross-check rule, and make no call when withdrawal, infructuous, partial or
default wording appears. No call stays "other". Recovered labels are unvalidated until the hand check passes.
"""
import re
from collections import defaultdict

from .crosscheck import TAIL_CHARS, operative_label

_DISPOSED = re.compile(r"^disposed\s+of+\b")
_GUARD = re.compile(
    r"withdr|infr[au]ctuous|not[- ]pressed|abate|partly|in part|modif|for default|non[- ]?prosecution|liberty"
)


def in_pool(disposal_nature) -> bool:
    """True for the disposed family, blank, or exactly 'Bail'. Withdrawn, closed and labelled wording are out."""
    if not isinstance(disposal_nature, str):
        return True
    text = re.sub(r"\s+", " ", disposal_nature).strip().lower()
    if _GUARD.search(text):
        return False
    return not text or text == "bail" or bool(_DISPOSED.match(text))


def recover_label(text) -> str | None:
    if not isinstance(text, str) or not text.strip():
        return None
    tail = re.sub(r"\s+", " ", text[-TAIL_CHARS:]).lower()
    if _GUARD.search(tail):
        return None
    return operative_label(text)


def coverage(frame) -> dict:
    """Counts per (court, wording): orders, called, granted, denied. Needs columns court, wording, label."""
    seen = defaultdict(lambda: {"n": 0, "called": 0, "granted": 0, "denied": 0})
    for court, wording, label in zip(frame["court"], frame["wording"], frame["label"]):
        bucket = seen[(court, wording)]
        bucket["n"] += 1
        if label in ("granted", "denied"):
            bucket["called"] += 1
            bucket[label] += 1
    return dict(seen)
