import json

import pytest

from bail_auditor.report.loader import IntegrityError, load_artifacts


def test_loads_a_consistent_run(phase3_dir):
    art = load_artifacts(phase3_dir)
    assert art.report["findings"]["robust"] == ["C"]
    assert len(art.regions) == len(art.report["regions"]) == 4
    assert art.exclusions["total"] == art.report["n_cases"]
    assert set(art.file_sha256) >= {"consistency_report.json", "groups.csv", "posthoc_quality.json"}
    assert art.era["label"].startswith("POST HOC") and art.quality["label"].startswith("POST HOC")


def test_missing_file_is_refused(phase3_dir):
    (phase3_dir / "posthoc_era.json").unlink()
    with pytest.raises(IntegrityError, match="missing artifact files"):
        load_artifacts(phase3_dir)


def test_tampered_csv_is_refused(phase3_dir):
    path = phase3_dir / "region_tests.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("A,", "Z,", 1), encoding="utf-8")
    with pytest.raises(IntegrityError, match="does not match the hash"):
        load_artifacts(phase3_dir)


def test_overridden_run_is_refused(phase3_dir):
    path = phase3_dir / "consistency_report.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    report["config_overridden"] = True
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(IntegrityError, match="overridden settings"):
        load_artifacts(phase3_dir)


def test_non_finite_json_is_refused(phase3_dir):
    path = phase3_dir / "posthoc_quality.json"
    path.write_text(path.read_text(encoding="utf-8").replace('"label": "POST HOC', '"x": NaN, "label": "POST HOC', 1),
                    encoding="utf-8")
    with pytest.raises(IntegrityError, match="non-finite"):
        load_artifacts(phase3_dir)


def test_unlabelled_posthoc_file_is_refused(phase3_dir):
    path = phase3_dir / "posthoc_era.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["label"] = "pre-registered"
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(IntegrityError, match="not labelled as a post-hoc"):
        load_artifacts(phase3_dir)


def test_case_counts_that_do_not_add_up_are_refused(phase3_dir):
    path = phase3_dir / "exclusions.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["eligible"] += 1
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(IntegrityError):  # the hash check fires first; either message is a refusal
        load_artifacts(phase3_dir)


def test_text_region_names_are_not_read_as_missing(phase3_dir):
    art = load_artifacts(phase3_dir)
    assert not art.regions["region"].isna().any()
    assert art.cases["group"].isna().sum() == (~art.cases["eligible"]).sum()
