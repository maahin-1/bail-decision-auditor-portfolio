import json

import pytest

from bail_auditor.report import views as V
from bail_auditor.report.checks import check_output
from bail_auditor.report.loader import IntegrityError, load_artifacts, load_external
from bail_auditor.report.render import build_report


def test_external_loads_and_is_optional(phase3_dir, ibps_dir):
    assert load_artifacts(phase3_dir).external is None
    art = load_artifacts(phase3_dir, ibps_dir)
    assert art.external.report["findings"]["robust"] == ["Bombay"]
    assert len(art.external.courts) == 4


def test_external_tampering_and_missing_files_are_refused(ibps_dir):
    path = ibps_dir / "court_tests.csv"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(IntegrityError, match="does not match the hash"):
        load_external(ibps_dir)
    path.unlink()
    with pytest.raises(IntegrityError, match="missing external-check files"):
        load_external(ibps_dir)


def test_external_report_claiming_reliable_labels_without_an_audit_is_refused(ibps_dir):
    path = ibps_dir / "ibps_report.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    report["label_audit"].update(reliable=True, correct=None)
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(IntegrityError, match="without a recorded label audit"):
        load_external(ibps_dir)


def test_view_marks_robust_courts_as_blocked_when_labels_fail(phase3_dir, ibps_dir):
    view = V.external_view(load_artifacts(phase3_dir, ibps_dir))
    bombay = next(c for c in view["courts"] if c["name"] == "Bombay")
    assert bombay["status"] == "robust" and bombay["status_short"] == "Meets rule, blocked by labels"
    assert "blocked by the label audit" in bombay["status_phrase"]
    assert all(c["status_phrase"].endswith(".") and not c["status_phrase"].endswith("..") for c in view["courts"])
    assert view["headline"] == "No court is reported as a headline finding."
    assert view["blocked_reason"].startswith("Outcome labels unreliable")
    assert view["label"]["passed"] is False


def test_scorecard_gets_a_failed_label_row_only_with_the_external_check(phase3_dir, ibps_dir):
    plain = V.scorecard_view(load_artifacts(phase3_dir))["rows"]
    full = V.scorecard_view(load_artifacts(phase3_dir, ibps_dir))["rows"]
    row = next(r for r in full if r["check"].startswith("Outcome labels in the external dataset"))
    assert row["verdict"] == "failed" and "53 of 60" in row["measured"]
    assert len(full) == len(plain) + 1


def test_external_page_is_built_linked_and_passes_the_checks(phase3_dir, ibps_dir, tmp_path):
    art = load_artifacts(phase3_dir, ibps_dir)
    out = tmp_path / "site"
    manifest = build_report(art, out)
    assert manifest["external_files_sha256"]["ibps_report.json"] == art.external.file_sha256["ibps_report.json"]
    page = (out / "external.html").read_text(encoding="utf-8")
    assert "External check: a third-party dataset" in page and "No court is reported as a headline finding." in page
    assert page.index("Can the labels be trusted?") < page.index("Court results")
    assert "Failed" in page and "53 clearly correct" in page
    for html in out.rglob("*.html"):
        assert 'href="' in html.read_text(encoding="utf-8")
    assert "External check</a>" in (out / "index.html").read_text(encoding="utf-8")
    assert check_output(out) == []


def test_without_external_artifacts_there_is_no_page_or_link(phase3_dir, tmp_path):
    out = tmp_path / "site"
    manifest = build_report(load_artifacts(phase3_dir), out)
    assert not (out / "external.html").exists() and manifest["external_files_sha256"] is None
    assert "External check" not in (out / "index.html").read_text(encoding="utf-8")


def test_external_numbers_trace_to_the_source_csv(phase3_dir, ibps_dir, tmp_path):
    art = load_artifacts(phase3_dir, ibps_dir)
    out = tmp_path / "site"
    build_report(art, out)
    page = (out / "external.html").read_text(encoding="utf-8")
    for row in art.external.courts.itertuples(index=False):
        for expected in (V.fmt_int(row.n), V.fmt_pct(row.observed_rate, 1), V.fmt_pct(row.expected_rate, 1),
                         V.fmt_pp(row.diff_pp), V.fmt_q(row.q)):
            assert expected in page, (row.region, expected)


def test_external_rebuild_is_byte_identical(phase3_dir, ibps_dir, tmp_path):
    art = load_artifacts(phase3_dir, ibps_dir)
    first = build_report(art, tmp_path / "a")
    second = build_report(art, tmp_path / "b")
    assert first == second
