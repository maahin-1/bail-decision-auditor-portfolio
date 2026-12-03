"""Helpers for the framing review (TRD section 5): where could a reader take an output as a prediction for one case?

Two mechanical scans: forbidden phrasing in text files, and free-text controls in the dashboard source. Counts and
short excerpts only; the review itself (reading each hit) is done by a person or reviewer and written into docs.
"""
import re
from pathlib import Path

NON_TEXT_INPUT_TYPES = {"checkbox", "radio", "range", "button", "submit", "hidden"}
_INPUT = re.compile(r"<input\b([^>]*)>?", re.IGNORECASE)
_TYPE = re.compile(r"""type\s*=\s*["']?([a-z-]+)""", re.IGNORECASE)


def scan_phrases(paths, phrases, root=None) -> list:
    """Lines containing any phrase (case-insensitive). Missing files are skipped."""
    root = Path(root) if root else None
    hits = []
    for path in map(Path, paths):
        if not path.is_file():
            continue
        name = path.relative_to(root).as_posix() if root else path.as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            low = line.lower()
            hits += [{"file": name, "line": number, "phrase": p, "excerpt": line.strip()[:160]} for p in phrases if p in low]
    return hits


def find_inputs(src_dir) -> list:
    """Free-text controls (textarea, text-like input, input without a type) in non-test dashboard source files."""
    src = Path(src_dir)
    found = []
    for path in sorted(src.rglob("*.tsx")):
        if ".test." in path.name:
            continue
        name = path.relative_to(src).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if re.search(r"<textarea\b", line, re.IGNORECASE):
                found.append({"file": name, "line": number, "control": "textarea"})
            for m in _INPUT.finditer(line):
                kind = _TYPE.search(m.group(1))
                if kind is None:
                    found.append({"file": name, "line": number, "control": "input (no type)"})
                elif kind.group(1).lower() not in NON_TEXT_INPUT_TYPES:
                    found.append({"file": name, "line": number, "control": f"input type={kind.group(1).lower()}"})
    return found
