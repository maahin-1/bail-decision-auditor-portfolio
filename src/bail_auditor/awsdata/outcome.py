"""Map the court-typed `disposal_nature` field to granted / denied / other.

Built from the 2020-2025 vocabulary of the bail case types (recorded 2026-10-18). Not yet hand-verified.
Wording that does not say who won ("Disposed Off", "Closed", "Bail") is OTHER, as is anything withdrawn,
dismissed for default or as infructuous, partly allowed, or modified. An unseen value is OTHER too, so a
new spelling can never turn into a granted or denied label by accident.
"""
import re

GRANTED, DENIED, OTHER = "granted", "denied", "other"

# The standard eCourts category lumps full and partial allowance together. It is kept as granted and the
# label check must say whether that holds.
_EXACT_GRANTED = {
    "allowed/partly allowed on merits",
    "allowed/partly allowed on merits/granted",
}
_NOT_A_RESULT = re.compile(
    r"withdr|default|prosecut|infr[au]ctuous|not pressed|not-pressed|abate|part(ly|ial)|in part|modif|remand|"
    r"transfer|maintain|other than merit|convert|revers|dropped|both|"
    r"\bnot\s+(allowed|granted)\b|disallow"
)
_GRANT = re.compile(r"\b(allowed|granted)\b")
_DENY = re.compile(r"\b(dismissed|dismised|rejected)\b")
_BOTH = re.compile(r"granted\s*/\s*rejected|rejected\s*/\s*granted")


def map_outcome(disposal_nature) -> str:
    if not isinstance(disposal_nature, str):
        return OTHER
    text = re.sub(r"\s+", " ", disposal_nature).strip().lower()
    if text in _EXACT_GRANTED:
        return GRANTED
    if not text or _NOT_A_RESULT.search(text) or _BOTH.search(text):
        return OTHER
    grant, deny = bool(_GRANT.search(text)), bool(_DENY.search(text))
    if grant and not deny:
        return GRANTED
    if deny and not grant:
        return DENIED
    return OTHER
