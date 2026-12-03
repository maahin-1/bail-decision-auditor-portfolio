import json

import pandas as pd
import pytest

from bail_auditor.dashboard import bundle as B
from bail_auditor.dashboard.lookup import ANY, MIN_CELL, cell_key
from bail_auditor.report.loader import IntegrityError


def make(inputs):
    return B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"])


def test_bundle_has_every_section_and_the_expected_raw_series(inputs):
    bundle = make(inputs)
    assert {"overview", "reliability", "regions", "groups", "findings", "external", "method", "lookup",
            "meta"} <= set(bundle)
    regions = bundle["regions"]["chart"]
    assert [r["diff_pp"] for r in regions] == sorted(r["diff_pp"] for r in regions)
    assert {"name", "n", "observed_rate", "expected_rate", "diff_pp", "q", "status"} <= set(regions[0])
    group = bundle["groups"]["chart"][0]
    assert group["crime_type"] and group["bail_type"] and group["n"] >= group["grants"]
    ok = [g for g in bundle["groups"]["chart"] if g["status"] == "ok"]
    assert ok and all(g["low"] <= g["grant_rate"] <= g["high"] for g in ok)
    power = bundle["reliability"]["power"]
    assert power["curve"] and {"points", "main", "robust"} <= set(power["curve"][0])
    decision = bundle["reliability"]["decision"]
    assert decision["baseline_arm"] == "tfidf_lr_platt" and decision["arms"]
    assert bundle["external"]["chart"] and bundle["meta"]["data_hash"]


def test_every_number_in_the_bundle_is_finite_and_json_strict(inputs):
    text = B._dump(make(inputs)).decode("utf-8")
    assert "NaN" not in text and "Infinity" not in text
    json.loads(text, parse_constant=lambda t: (_ for _ in ()).throw(AssertionError(t)))


def test_no_case_text_reaches_the_bundle(inputs):
    text = B._dump(make(inputs)).decode("utf-8")
    assert "SECRETFACT" not in text and "fact_summary" not in text


def test_lookup_totals_reconcile_with_the_case_table(inputs):
    bundle = make(inputs)
    df = pd.read_csv(inputs["csv"])
    for category, part in df.groupby("crime_type"):
        cell = bundle["lookup"]["cells"][cell_key(category, ANY, ANY, ANY)]
        assert cell["n"] == len(part) and cell["grants"] == int((part["outcome"] == "bail_granted").sum())
    assert all(c["n"] >= MIN_CELL for c in bundle["lookup"]["cells"].values())


def test_a_unified_table_that_is_not_the_audited_file_is_refused(inputs):
    pd.read_csv(inputs["csv"]).head(300).to_csv(inputs["csv"], index=False)
    with pytest.raises(IntegrityError, match="hash"):
        make(inputs)


def test_tampered_audit_artifacts_are_refused(inputs):
    path = inputs["phase3"] / "region_tests.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("0.", "0.0", 1), encoding="utf-8")
    with pytest.raises(IntegrityError):
        make(inputs)


def test_a_smoke_run_of_the_decision_experiment_is_refused(inputs):
    doc = json.loads(inputs["decision"].read_text(encoding="utf-8"))
    doc["environment"]["smoke"] = True
    inputs["decision"].write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(IntegrityError, match="smoke"):
        make(inputs)


def test_region_case_tables_have_exactly_the_four_phase4_fields(inputs):
    bundle = make(inputs)
    tables = [v["cases"] for v in bundle["findings"]["flagged"] + bundle["regions"]["tested"] if v.get("cases")]
    assert tables and all(set(c) == B.REGION_CASE_FIELDS for t in tables for c in t)
    tables[0][0]["gender"] = "x"
    assert any("cases[0]" in p for p in B.check_bundle(bundle))


def test_a_decision_result_without_an_environment_record_is_refused(inputs):
    doc = json.loads(inputs["decision"].read_text(encoding="utf-8"))
    del doc["environment"]
    inputs["decision"].write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(IntegrityError, match="environment"):
        make(inputs)


def test_forbidden_wording_blocks_the_build(inputs, monkeypatch):
    original = B.V.scorecard_view

    def bad(art):
        view = original(art)
        view["headline"] = "Your case will be granted."
        return view

    monkeypatch.setattr(B.V, "scorecard_view", bad)
    with pytest.raises(B.BundleError, match="forbidden phrase"):
        make(inputs)


def test_check_bundle_flags_extra_case_fields_and_small_cells(inputs):
    bundle = make(inputs)
    assert B.check_bundle(bundle) == []
    bundle["lookup"]["cases"][0]["name"] = "someone"
    first = next(iter(bundle["lookup"]["cells"].values()))
    first["n"] = 2
    problems = B.check_bundle(bundle)
    assert any("fields" in p for p in problems) and any("below the minimum" in p for p in problems)


def test_write_is_deterministic_and_manifest_comes_last(inputs, tmp_path):
    first, second = tmp_path / "a", tmp_path / "b"
    m1 = B.write_bundle(make(inputs), first)
    m2 = B.write_bundle(make(inputs), second)
    assert (first / "bundle.json").read_bytes() == (second / "bundle.json").read_bytes() and m1 == m2
    assert sorted(p.name for p in first.iterdir()) == ["bundle.json", "manifest.json"]
    assert (first / "manifest.json").stat().st_mtime_ns >= (first / "bundle.json").stat().st_mtime_ns
    assert m1["bundle_sha256"] and len(m1["build_id"]) == 16 and "unified_cases.csv" in m1["sources"]
    (first / "bundle.json.tmp").write_text("partial", encoding="utf-8")
    B.write_bundle(make(inputs), first)
    assert sorted(p.name for p in first.iterdir()) == ["bundle.json", "manifest.json"]
