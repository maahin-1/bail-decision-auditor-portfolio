"""Text windows of an order for the local classifier ladder (plan section "Classifier on v2").

HEAD: first HEAD_CHARS characters after the Phase 2 outcome-phrase mask. TAIL: last TAIL_CHARS characters,
unmasked, used only as a leakage control. Text stays on this machine and is never written to a report.
"""
import re

from bail_auditor.modeling.prepare import mask_outcome_phrases

HEAD_CHARS = 1500
TAIL_CHARS = 1500


def windows(text) -> tuple[str, str]:
    if not isinstance(text, str) or not text.strip():
        return "", ""
    plain = re.sub(r"\s+", " ", text).strip()
    return mask_outcome_phrases(plain)[:HEAD_CHARS], plain[-TAIL_CHARS:]
