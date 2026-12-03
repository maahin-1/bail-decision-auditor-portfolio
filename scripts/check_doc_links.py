"""Check that every local link in the Markdown files, and every document the historical-evidence spec relies on, resolves to a file in this tree.

  python scripts/check_doc_links.py [ROOT]        # default: the repository root; exit 1 if anything is missing

Links to http(s) and mailto are not followed (no network). A link to a folder resolves if the folder exists. Anchors (#...) are not checked.
Run it on the public candidate to prove the candidate does not point at a file it leaves out.
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

LINK = re.compile(r"(?<!\!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
REFERENCE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(\S+)")
HREF = re.compile(r"""href=["']([^"']+)["']""", re.IGNORECASE)
IMAGE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)\)")
SKIP_DIRS = {"node_modules", ".git", "dist", "artifacts", "__pycache__", ".venv", "venv", ".pytest_cache"}


def markdown_files(root: Path):
    for p in sorted(root.rglob("*.md")):
        if not any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            yield p


def _exists_exactly(path: Path) -> bool:
    """The path exists with the same letter case as written, so a link that works on Windows also works on Linux."""
    if not path.exists():
        return False
    try:
        return path.name in {p.name for p in path.parent.iterdir()}
    except OSError:
        return True


def broken_links(root: Path) -> list:
    problems = []
    for md in markdown_files(root):
        text = md.read_text(encoding="utf-8", errors="replace")
        in_fence = False
        for lineno, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith(("```", "~~~")):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for target in LINK.findall(line) + IMAGE.findall(line) + REFERENCE.findall(line) + HREF.findall(line):
                if re.match(r"^(?:[a-z][a-z0-9+.-]*:|#|//)", target, re.IGNORECASE):
                    continue
                path = unquote(target.split("#", 1)[0])
                if not path:
                    continue
                resolved = (md.parent / path).resolve()
                if not resolved.is_relative_to(root.resolve()) or not _exists_exactly(resolved):
                    problems.append(f"{md.relative_to(root).as_posix()}:{lineno}: {target}")
    return problems


def broken_evidence(root: Path) -> list:
    """Documents named by the historical-run specs must exist, and each quoted excerpt must appear in its document."""
    problems = []
    for spec_path in sorted((root / "experiments").glob("historical_runs*.json")):
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        for run in spec.get("runs", []):
            for doc in run.get("documents", []):
                target = root / doc["path"]
                if not target.is_file():
                    problems.append(f"{spec_path.name}: {run['run_id']}: document {doc['path']} is not in this tree")
                    continue
                norm = lambda s: re.sub(r"\s+", " ", re.sub(r"[*`]", "", s)).strip()  # noqa: E731
                if norm(doc["quote"]) not in norm(target.read_text(encoding="utf-8", errors="replace")):
                    problems.append(f"{spec_path.name}: {run['run_id']}: the quote is not in {doc['path']}")
    return problems


def main(argv=None) -> int:
    root = Path((argv or sys.argv[1:] or [Path(__file__).resolve().parent.parent])[0]).resolve()
    problems = broken_links(root) + broken_evidence(root)
    print(json.dumps({"root": str(root), "markdown_files": sum(1 for _ in markdown_files(root)), "problems": problems[:50], "ok": not problems}, indent=1))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
