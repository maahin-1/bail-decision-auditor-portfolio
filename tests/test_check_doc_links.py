"""The link and evidence checker: it must find a missing target, a missing excerpt and a missing document, and pass a consistent tree."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_doc_links as C  # noqa: E402


def _tree(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "experiments").mkdir()
    (tmp_path / "docs" / "A.md").write_text("see [b](B.md), [web](https://example.org/x), [anchor](#top) and [up](../README.md#x)\n```\n[inside a fence](missing.md)\n```\n", encoding="utf-8")
    (tmp_path / "docs" / "B.md").write_text("The figure 0.5 was recorded.\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("[a](docs/A.md)\n", encoding="utf-8")
    (tmp_path / "experiments" / "historical_runs_t.json").write_text(json.dumps({"runs": [{"run_id": "r", "documents": [{"path": "docs/B.md", "quote": "The figure 0.5 was recorded"}]}]}), encoding="utf-8")
    return tmp_path


def test_a_consistent_tree_passes(tmp_path):
    root = _tree(tmp_path)
    assert C.broken_links(root) == [] and C.broken_evidence(root) == []


def test_a_missing_link_target_is_found_with_its_position(tmp_path):
    root = _tree(tmp_path)
    (root / "docs" / "B.md").unlink()
    problems = C.broken_links(root)
    assert problems == ["docs/A.md:1: B.md"]
    assert any("is not in this tree" in p for p in C.broken_evidence(root))


def test_a_quote_that_is_not_in_its_document_is_found(tmp_path):
    root = _tree(tmp_path)
    (root / "docs" / "B.md").write_text("A different sentence.\n", encoding="utf-8")
    assert any("the quote is not in docs/B.md" in p for p in C.broken_evidence(root))


def test_this_repository_has_no_broken_local_link_and_its_evidence_resolves():
    private = lambda p: (lambda src: src.startswith("docs/superpowers/") or src.startswith(("docs/CLAUDE-", "docs/PHASE", "docs/PORTFOLIO", "docs/PROJECT-AUDIT")))(p.split(":")[0])  # noqa: E731
    assert all(private(p) for p in C.broken_links(ROOT)), C.broken_links(ROOT)   # only the private documents (absent from the public tree) may have broken links
    assert C.broken_evidence(ROOT) == []


def test_links_that_leave_the_tree_or_use_reference_or_href_syntax_are_found(tmp_path):
    root = _tree(tmp_path)
    (root / "docs" / "C.md").write_text("[out](../../outside.md)\n[ref]: b.md\n[ref2]: Missing.md\n<a href=\"gone.md\">x</a>\n~~~\n[fenced](nothere.md)\n~~~\n", encoding="utf-8")
    found = C.broken_links(root)
    assert "docs/C.md:1: ../../outside.md" in found
    assert "docs/C.md:3: Missing.md" in found and "docs/C.md:4: gone.md" in found
    assert not any("nothere" in p for p in found) and not any(p.endswith(": b.md") for p in found)
