import json
import re

import pytest

from bail_auditor.report import views as V
from bail_auditor.report.checks import check_output
from bail_auditor.report.loader import load_artifacts
from bail_auditor.report.render import OutputCheckError, build_report


@pytest.fixture
def built(phase3_dir, tmp_path):
    art = load_artifacts(phase3_dir)
    out = tmp_path / "site"
    manifest = build_report(art, out)
    return art, out, manifest


def test_expected_pages_exist(built):
    art, out, manifest = built
    names = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    assert {"index.html", "findings.html", "method.html", "regions/index.html", "groups/index.html",
            "static/report.css", "manifest.json"} <= names
    for region in art.regions["region"]:
        assert f"regions/{V.slugify(region)}.html" in names
    for group in art.group_overview["group"]:
        assert f"groups/{V.slugify(group)}.html" in names
    assert manifest["pages"] == len([n for n in names if n.endswith(".html")])
    assert check_output(out) == []


def test_rebuild_is_byte_identical(phase3_dir, tmp_path):
    art = load_artifacts(phase3_dir)
    first = build_report(art, tmp_path / "a")
    second = build_report(art, tmp_path / "b")
    assert first == second
    for rel in first["files"]:
        assert (tmp_path / "a" / rel).read_bytes() == (tmp_path / "b" / rel).read_bytes()


def test_scorecard_is_the_first_page_and_shows_the_failures(built):
    _, out, _ = built
    text = (out / "index.html").read_text(encoding="utf-8")
    assert "<h1>Reliability scorecard</h1>" in text
    assert "0.674" in text and "0.715" in text and "1.917" in text
    assert text.count("Failed") >= 2 and "Not measured" in text
    assert "not show the courts are consistent" in text


def test_numbers_on_region_pages_trace_to_the_source_csv(built):
    art, out, _ = built
    for row in art.regions.itertuples(index=False):
        text = (out / "regions" / f"{V.slugify(row.region)}.html").read_text(encoding="utf-8")
        for expected in (V.fmt_int(row.n), V.fmt_int(row.observed_grants), V.fmt_num(row.expected_grants),
                         V.fmt_pct(row.observed_rate, 1), V.fmt_pct(row.expected_rate, 1),
                         V.fmt_pp(row.diff_pp), V.fmt_q(row.q)):
            assert expected in text, (row.region, expected)


def test_numbers_on_group_pages_trace_to_the_source_csv(built):
    art, out, _ = built
    for row in art.group_overview.itertuples(index=False):
        text = (out / "groups" / f"{V.slugify(row.group)}.html").read_text(encoding="utf-8")
        assert V.fmt_int(row.n) in text and V.fmt_int(row.grants) in text and V.fmt_int(row.denials) in text


def test_case_table_only_for_flagged_regions_and_has_four_fields(built):
    art, out, _ = built
    flagged = (out / "regions" / "c.html").read_text(encoding="utf-8")
    plain = (out / "regions" / "a.html").read_text(encoding="utf-8")
    assert "Cases behind this result" in flagged and "Cases behind this result" not in plain
    header = re.search(r"Cases behind this result.*?<thead><tr>(.*?)</tr></thead>", flagged, re.S).group(1)
    assert re.findall(r"<th>(.*?)</th>", header) == ["Case reference", "Court", "Year", "Comparison group"]
    ids = art.report["findings"]["cases_in_flagged_regions"]["robust"]["C"]
    assert all(i in flagged for i in ids)


def test_all_links_resolve_and_nothing_is_external(built):
    _, out, _ = built
    for page in out.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert "http://" not in text and "https://" not in text
        for target in re.findall(r'(?:href|src)="([^"#]+)', text):
            assert (page.parent / target).resolve().is_file(), (page.name, target)


def test_builder_refuses_output_inside_artifacts(phase3_dir):
    art = load_artifacts(phase3_dir)
    with pytest.raises(ValueError):
        build_report(art, phase3_dir / "site")
    with pytest.raises(ValueError):
        build_report(art, phase3_dir)


def test_rebuild_removes_stale_pages_it_owns(built, phase3_dir):
    art, out, _ = built
    (out / "regions" / "stale.html").write_text("<html></html>", encoding="utf-8")
    (out / "old.html").write_text("<html></html>", encoding="utf-8")
    (out / "notes.txt").write_text("keep me", encoding="utf-8")
    build_report(art, out)
    assert not (out / "regions" / "stale.html").exists() and not (out / "old.html").exists()
    assert (out / "notes.txt").exists()


def test_checks_catch_forbidden_wording_broken_links_and_leaks(tmp_path):
    (tmp_path / "ok.html").write_text('<a href="ok.html">x</a>', encoding="utf-8")
    assert check_output(tmp_path) == []
    (tmp_path / "bad.html").write_text(
        '<p>You are likely to win. Predict it.</p><a href="missing.html">m</a><a href="https://x.org">e</a>'
        '<script>1</script><p>SECRET-VALUE</p>', encoding="utf-8")
    problems = " | ".join(check_output(tmp_path, forbidden_values=["SECRET-VALUE"]))
    for needle in ("likely to", "predict", "broken link", "external reference", "active content", "leaked source"):
        assert needle in problems


def test_a_failing_check_blocks_the_manifest(phase3_dir, tmp_path, monkeypatch):
    art = load_artifacts(phase3_dir)
    monkeypatch.setattr("bail_auditor.report.render.check_output", lambda out, forbidden_values=(): ["boom"])
    with pytest.raises(OutputCheckError, match="boom"):
        build_report(art, tmp_path / "site")
    assert not (tmp_path / "site" / "manifest.json").exists()


def test_manifest_records_sources(built):
    art, out, manifest = built
    on_disk = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert on_disk == manifest and manifest["build_id"] == art.report["data_sha256"][:16]
    assert manifest["source_files_sha256"]["consistency_report.json"] == art.file_sha256["consistency_report.json"]
