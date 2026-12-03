import math

import pytest

from bail_auditor.report import constants as C
from bail_auditor.report import views as V
from bail_auditor.report.loader import load_artifacts


def test_formatters_handle_missing_and_edges():
    assert V.fmt_pct(0.6368, 1) == "63.7%" and V.fmt_pct(None) == "n/a" and V.fmt_pct(math.nan) == "n/a"
    assert V.fmt_pp(16.46) == "+16.5 points" and V.fmt_pp(-4.06) == "-4.1 points" and V.fmt_pp(None) == "n/a"
    assert V.fmt_q(0.0004) == "<0.001" and V.fmt_q(0.0252) == "0.025" and V.fmt_q(None) == "n/a"
    assert V.fmt_int(1337) == "1,337" and V.fmt_num(73.79166, 1) == "73.8"


def test_slugs_are_unique_and_safe():
    slugs = V.unique_slugs(["Jammu & Kashmir", "Attempt to Murder | Anticipatory"])
    assert slugs == {"Jammu & Kashmir": "jammu-kashmir",
                     "Attempt to Murder | Anticipatory": "attempt-to-murder-anticipatory"}
    with pytest.raises(ValueError):
        V.unique_slugs(["A b", "a-b"])
    with pytest.raises(ValueError):
        V.unique_slugs(["!!!"])


def test_every_status_and_direction_has_a_fixed_phrase():
    assert set(V.STATUS_PHRASE) == set(V.STATUS_SHORT) == {"robust", "sensitive", "untestable", "not flagged"}
    assert set(V.DIRECTION_PHRASE) == {"stricter", "more lenient", "none"}
    assert "not evidence of consistency" in V.STATUS_PHRASE["not flagged"]


def test_region_view_matches_the_source_rows(phase3_dir):
    art = load_artifacts(phase3_dir)
    slugs = V.unique_slugs(art.regions["region"])
    row = art.regions[art.regions["region"] == "C"].iloc[0]
    view = V.region_view(art, "C", slugs)
    assert view["n"] == V.fmt_int(row["n"]) and view["observed_grants"] == V.fmt_int(row["observed_grants"])
    assert view["expected_grants"] == V.fmt_num(row["expected_grants"])
    assert view["q"] == V.fmt_q(row["q"]) and view["diff"] == V.fmt_pp(row["diff_pp"])
    assert view["status"] == "robust" and view["status_short"] == "Headline finding"
    assert view["sentence"].startswith(f"Of {view['n']} comparable cases in C, ")
    assert view["cases"] and set(view["cases"][0]) == {"case_id", "court", "year", "group"}
    assert [r["name"] for r in view["stress"]][0].startswith("Decision era")
    assert len(view["stress"]) == 4 and all(r["kind"].startswith("Post hoc, ") for r in view["stress"])


def test_unflagged_region_has_no_case_table(phase3_dir):
    art = load_artifacts(phase3_dir)
    slugs = V.unique_slugs(art.regions["region"])
    assert V.region_view(art, "A", slugs)["cases"] is None


def test_scorecard_reports_failures_and_pending_items(phase3_dir):
    art = load_artifacts(phase3_dir)
    view = V.scorecard_view(art)
    verdicts = {r["check"]: r["verdict"] for r in view["rows"]}
    assert verdicts["Fine-tuned outcome classifier against a simple bag-of-words baseline"] == "failed"
    assert verdicts["Outcome-blind text embeddings recover offense-section structure"] == "failed"
    assert verdicts["Calibration of the outcome classifier's confidence"] == "info"
    assert verdicts["An open decision model trained for calibrated confidence improves on that baseline"] == "failed"
    assert verdicts["Owner's manual review of the cross-check mismatches (TRD section 5)"] == "not_measured"
    assert view["n_robust"] == 1 and "C" in view["headline"]
    assert view["eligible"] == V.fmt_int(art.exclusions["eligible"])
    assert all(p["robust_width"] <= p["main_width"] + 1e-9 for p in view["power"])


def test_findings_lists_flagged_regions_first(phase3_dir):
    art = load_artifacts(phase3_dir)
    view = V.findings_view(art, V.unique_slugs(art.regions["region"]))
    assert [i["name"] for i in view["flagged"]][0] == "C" and view["n_robust"] == 1


def test_group_view_counts_cases_per_region(phase3_dir):
    art = load_artifacts(phase3_dir)
    name = art.group_overview.sort_values("n").iloc[-1]["group"]
    region_slugs = V.unique_slugs(art.regions["region"])
    view = V.group_view(art, name, V.unique_slugs(art.group_overview["group"]), region_slugs)
    eligible = art.cases[art.cases["eligible"] & (art.cases["group"] == name)]
    assert sum(int(r["n"].replace(",", "")) for r in view["by_region"]) == len(eligible)
    assert view["n"] == V.fmt_int(len(eligible))


def test_regions_index_separates_tested_and_untested(phase3_dir):
    art = load_artifacts(phase3_dir)
    view = V.regions_index_view(art, V.unique_slugs(art.regions["region"]))
    assert [r["name"] for r in view["tested"]] == sorted(art.regions["region"])
    assert view["untested"] == []


def test_method_view_exposes_frozen_settings(phase3_dir):
    art = load_artifacts(phase3_dir)
    view = V.method_view(art)
    assert {"key": "q", "value": "0.05"} in view["config"]
    assert len(view["posthoc"]) == 3 and view["data_hash_short"] == art.report["data_sha256"][:16]


def test_stored_caveat_pointers_are_replaced_with_page_references(phase3_dir):
    art = load_artifacts(phase3_dir)
    text = " ".join(V.scorecard_view(art)["caveats"])
    assert "power.drops" not in text and "tier_unknown_by_crime_type" not in text
    assert "see the Method page" in text and "table by region on this page" in text


def test_scorecard_has_a_per_region_power_table(phase3_dir):
    art = load_artifacts(phase3_dir)
    table = V.scorecard_view(art)["power_by_region"]
    assert [r["name"] for r in table["rows"]] == sorted(art.regions["region"])
    assert len(table["heads"]) == len(table["rows"][0]["cells"]) == 3


def test_method_view_lists_cases_without_a_tier(phase3_dir):
    art = load_artifacts(phase3_dir)
    view = V.method_view(art)
    assert view["tier_dropped"] == V.fmt_int(art.report["tier_dropped"])
    assert {u["crime_type"] for u in view["tier_unknown"]} == set(art.report["tier_unknown_by_crime_type"])


def test_scorecard_survives_a_run_with_no_checkable_cases(phase3_dir):
    import dataclasses

    art = load_artifacts(phase3_dir)
    empty = art.annotation_summary.assign(checkable=0, consistent=0)
    rows = V.scorecard_view(dataclasses.replace(art, annotation_summary=empty))["rows"]
    row = next(r for r in rows if r["check"].startswith("Labels agree"))
    assert row["measured"] == "0 of 0 checkable cases consistent (n/a)"


def test_scorecard_records_the_larger_data_work_without_claiming_a_finding(phase3_dir):
    art = load_artifacts(phase3_dir)
    rows = {r["check"]: r for r in V.scorecard_view(art)["rows"]}
    data = rows["Larger data set: High Court orders from the AWS Open Data release"]
    assert data["verdict"] == "info" and "36,547" in data["measured"] and "not hand-checked" in data["measured"]
    review = rows["Hand check of the larger data set's outcome labels"]
    assert review["verdict"] == "not_measured" and "97.6%" in review["measured"]
    method = rows["Regional audit method on the larger data set"]
    assert method["verdict"] == "info" and "no comparison group" in method["measured"]
    rates = rows["Court grant rates adjusted for offense type and bail type (eight-court sample, superseded)"]
    assert rates["verdict"] == "info" and "35.5" in rates["measured"] and "57.8%" in rates["measured"]
    assert "superseded" in rates["measured"] and "mis-coded" in rates["measured"]
    text = rows["Text of an order adds to court and offense type in a classifier (larger data set)"]
    assert text["verdict"] == "failed" and "Data-validity gate: not met" in text["measured"] and "0.984" in text["measured"]
    for row in (data, review, method, rates, text):
        assert row["recorded"].endswith("2026-10-19") and row["verdict_label"]


def test_scorecard_records_the_model_reading_and_the_corrected_three_court_result_without_overclaiming(phase3_dir):
    art = load_artifacts(phase3_dir)
    rows = {r["check"]: r for r in V.scorecard_view(art)["rows"]}
    read = rows["Model reading of the outcome labels in three courts (Allahabad, Kerala, Uttarakhand)"]
    assert read["verdict"] == "info" and "352 of 360" in read["measured"] and "97.8%" in read["measured"]
    assert "No person has read" in read["measured"] and "owner-delegated" in read["measured"]
    three = rows["Court grant rates adjusted for offense type and bail type (three courts with checked labels)"]
    assert three["verdict"] == "info" and "76.4%" in three["measured"] and "89.7%" in three["measured"]
    assert "13.2" in three["measured"] and "10.6" in three["measured"] and "9.5" in three["measured"]
    assert "not a finding of inconsistency" in three["measured"]
    hand = rows["Hand check of the larger data set's outcome labels"]
    assert hand["verdict"] == "not_measured"            # still true: no person has read the orders
    for row in (read, three):
        assert row["recorded"].endswith("2026-10-27") and row["verdict_label"]


def test_scorecard_marks_the_eight_court_gap_as_not_comparable(phase3_dir):
    art = load_artifacts(phase3_dir)
    rows = {r["check"]: r for r in V.scorecard_view(art)["rows"]}
    eight = rows["Court grant rates adjusted for offense type and bail type (eight courts, earlier section reader, not comparable)"]
    assert eight["verdict"] == "info" and "30.5" in eight["measured"] and "57.6%" in eight["measured"]
    assert "14%" in eight["measured"] and "not a difference between courts" in eight["measured"]
    assert eight["recorded"].endswith("2026-10-28") and eight["verdict_label"]


def test_scorecard_records_the_agent_review_and_keeps_the_human_rows_open(phase3_dir):
    art = load_artifacts(phase3_dir)
    rows = {r["check"]: r for r in V.scorecard_view(art)["rows"]}
    agent = rows["Independent agent review of 30 orders and the 48 mismatches (owner-delegated)"]
    assert agent["verdict"] == "info" and agent["recorded"].endswith("2026-11-03")
    for text in ("30 of 30", "10 of 10", "16 wrong", "19 arguable", "13", "not hand-checked", "no person has read"):
        assert text in agent["measured"], text
    assert rows["Hand check of the larger data set's outcome labels"]["verdict"] == "not_measured"
    assert rows["Owner's manual review of the cross-check mismatches (TRD section 5)"]["verdict"] == "not_measured"


def test_scorecard_records_the_audit_rerun_without_claiming_a_finding(phase3_dir):
    art = load_artifacts(phase3_dir)
    rows = {r["check"]: r for r in V.scorecard_view(art)["rows"]}
    rerun = rows["Regional audit rerun without the labels the agent review called wrong (post hoc)"]
    assert rerun["verdict"] == "info" and rerun["recorded"].endswith("2026-11-04")
    for text in ("16 of 1,063", "0 robust", "Punjab", "Maharashtra", "0.062", "0.048", "not a random sample",
                 "no person has read", "main result is unchanged"):
        assert text in rerun["measured"], text


def test_scorecard_records_the_jharkhand_rule_check_and_the_four_court_rates(phase3_dir):
    art = load_artifacts(phase3_dir)
    rows = {r["check"]: r for r in V.scorecard_view(art)["rows"]}
    rule = rows["Jharkhand wording \"Bail\" read as granted (fresh sample)"]
    assert rule["verdict"] == "info" and rule["recorded"].endswith("2026-11-02") and rule["verdict_label"]
    for text in ("150 of 150", "20 of 20", "97.5%", "130", "no person has read", "rule-recovered"):
        assert text in rule["measured"], text
    four = rows["Court grant rates adjusted for offense type and bail type (four courts, earlier section reader)"]
    assert four["verdict"] == "info" and four["recorded"].endswith("2026-11-02")
    for text in ("76.4%", "88.5%", "12.1 points", "8.3 to 17.6", "10.0 points", "not a finding of inconsistency"):
        assert text in four["measured"], text


def test_scorecard_records_the_selection_check_with_both_gaps_and_the_reader_agreement(phase3_dir):
    art = load_artifacts(phase3_dir)
    rows = {r["check"]: r for r in V.scorecard_view(art)["rows"]}
    sel = rows["Orders without a recorded outcome, sampled (eight courts, crude rates)"]
    assert sel["verdict"] == "info" and sel["recorded"].endswith("2026-10-29") and sel["verdict_label"]
    for text in ("35.4", "28.9", "155 of 160", "no person has read", "not adjusted for offense type", "up to 25 points"):
        assert text in sel["measured"], text
    assert "not hand-checked" in sel["measured"] and "alone do not explain the gap" in sel["measured"]



LADDER_ROW = "Text of an order adds to court and offense type in a classifier (larger data set)"


def test_scorecard_does_not_present_the_ladder_numerical_pass_as_valid_evidence(phase3_dir):
    art = load_artifacts(phase3_dir)
    row = {r["check"]: r for r in V.scorecard_view(art)["rows"]}[LADDER_ROW]
    assert row["verdict"] == "failed"
    for text in ("Numerical gate: met", "Data-validity gate: not met", "Claim allowed: no", "historical scores, unchanged"):
        assert text in row["measured"], text


def test_scorecard_ladder_row_passes_only_when_both_gates_pass(phase3_dir, monkeypatch):
    art = load_artifacts(phase3_dir)
    for numerical, validity, expected in ((True, False, "failed"), (False, True, "failed"), (True, True, "passed")):
        monkeypatch.setitem(C.LADDER_ASSESSMENT, "numerical_gate", numerical)
        monkeypatch.setitem(C.LADDER_ASSESSMENT, "data_validity_gate", validity)
        row = {r["check"]: r for r in V.scorecard_view(art)["rows"]}[LADDER_ROW]
        assert row["verdict"] == expected, (numerical, validity)
