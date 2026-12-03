from bail_auditor.report.framing import find_inputs, scan_phrases

PHRASES = ("predict", "your case", "likely to")


def test_scan_finds_phrases_with_file_line_and_excerpt_case_insensitively(tmp_path):
    (tmp_path / "a.md").write_text("fine line\nNo per-case Prediction is made.\nlast", encoding="utf-8")
    (tmp_path / "b.tsx").write_text("<p>Likely to be fine</p>", encoding="utf-8")
    hits = scan_phrases([tmp_path / "a.md", tmp_path / "b.tsx"], PHRASES, root=tmp_path)
    assert [(h["file"], h["line"], h["phrase"]) for h in hits] == [("a.md", 2, "predict"), ("b.tsx", 1, "likely to")]
    assert "Prediction is made" in hits[0]["excerpt"] and len(hits[0]["excerpt"]) <= 160


def test_scan_of_clean_files_returns_nothing_and_skips_missing_files(tmp_path):
    (tmp_path / "ok.md").write_text("cases like this, of 40 comparable decided cases", encoding="utf-8")
    assert scan_phrases([tmp_path / "ok.md", tmp_path / "gone.md"], PHRASES, root=tmp_path) == []


def test_find_inputs_lists_free_text_controls_but_not_selects(tmp_path):
    (tmp_path / "View.tsx").write_text('<select id="a"></select>\n<input type="checkbox" />\n<input type="text" />\n<textarea />', encoding="utf-8")
    (tmp_path / "View.test.tsx").write_text("<textarea />", encoding="utf-8")
    found = find_inputs(tmp_path)
    assert [(f["file"], f["line"], f["control"]) for f in found] == [("View.tsx", 3, "input type=text"), ("View.tsx", 4, "textarea")]


def test_an_input_without_a_type_counts_as_text(tmp_path):
    (tmp_path / "X.tsx").write_text("<input value={v} />\n<input type=\"search\" />\n<input type=\"range\" />", encoding="utf-8")
    assert [f["control"] for f in find_inputs(tmp_path)] == ["input (no type)", "input type=search"]
