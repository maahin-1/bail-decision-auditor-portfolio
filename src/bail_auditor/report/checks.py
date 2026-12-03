"""Checks run on every generated report before it is accepted (PRD FR-6 framing guardrails)."""
import re
from pathlib import Path

from ..audit.report import FORBIDDEN_PHRASES

EXTRA_FORBIDDEN_PHRASES = ("predict", "probability of bail", "will get bail", "you should")
ACTIVE_CONTENT = ("<script", "<iframe", "onclick=", "onerror=", "onload=", "javascript:")
LINK = re.compile(r'(?:href|src)="([^"]*)"')
SCHEME = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//)")


def check_output(out_dir, forbidden_values=()) -> list:
    """Return a list of problems (empty means the report is acceptable)."""
    out = Path(out_dir)
    problems = []
    phrases = tuple(FORBIDDEN_PHRASES) + EXTRA_FORBIDDEN_PHRASES
    pages = sorted(out.rglob("*.html"))
    if not pages:
        return [f"no HTML pages found in {out}"]
    for page in pages:
        rel = page.relative_to(out).as_posix()
        text = page.read_text(encoding="utf-8")
        lowered = text.lower()
        problems += [f"{rel}: forbidden phrase {p!r}" for p in phrases if p in lowered]
        problems += [f"{rel}: active content {a!r}" for a in ACTIVE_CONTENT if a in lowered]
        problems += [f"{rel}: leaked source value {v!r}" for v in forbidden_values if v and v in text]
        for target in LINK.findall(text):
            if target.startswith("#"):
                continue
            if SCHEME.match(target.lower()):
                problems.append(f"{rel}: external reference {target!r}")
                continue
            if not (page.parent / target.split("#")[0]).resolve().is_file():
                problems.append(f"{rel}: broken link {target!r}")
    return problems
