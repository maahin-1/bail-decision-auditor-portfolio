"""Pure functions that turn loaded artifacts into plain view models for the templates.

All prose is produced here from fixed templates; the only free text that comes from data is region,
crime-type, group and court names and anonymous case ids.
"""
import math
import re

import pandas as pd

from ..audit.label_review import ARGUABLE_LABELS, CLEAR_LABEL_ERRORS, MISMATCHES_REVIEWED, RANDOM_SAMPLE
from ..awsdata.verdict import make_verdict
from . import constants as C

STATUS_PHRASE = {
    "robust": "Headline finding: flagged by the main analysis and confirmed by the punishment-tier and "
              "criminal-history analyses.",
    "sensitive": "Signal, not confirmed: flagged by the main analysis but not confirmed by every check.",
    "untestable": "Could not be fully checked: too few cases for a sensitivity analysis.",
    "not flagged": "No difference detected at the pre-set threshold. This is not evidence of consistency; see the "
                   "detection limit.",
}
STATUS_SHORT = {
    "robust": "Headline finding",
    "sensitive": "Signal, not confirmed",
    "untestable": "Could not be fully checked",
    "not flagged": "No difference detected",
}
DIRECTION_PHRASE = {
    "stricter": "granted less often than comparable cases elsewhere",
    "more lenient": "granted more often than comparable cases elsewhere",
    "none": "no clear direction",
}
GROUP_STATUS_PHRASE = {"ok": "Enough cases to compare", "insufficient data": "Too few cases to compare"}
VERDICT_LABEL = {"passed": "Passed", "failed": "Failed", "not_measured": "Not measured", "info": "Informational"}
EXCLUSION_LABEL = {
    "not_bail1200": "Not from the Bail1200 dataset",
    "bail_cancellation_case": "Bail cancellation case",
    "bail_cancellation_unknown": "Bail cancellation status unknown",
    "bail_type_not_regular_or_anticipatory": "Bail type is neither regular nor anticipatory",
    "missing_crime_type": "Crime type missing",
    "missing_region": "Region missing",
    "invalid_outcome": "Outcome missing or invalid",
}
STRESS_TESTS = (
    ("label_errors_excluded", "Clear crime-type label errors excluded"),
    ("bns_upper_bound", "New-code (BNS) cases: section-based grouping ignored"),
    ("narcotics_quantity", "Narcotics quantity class held fixed"),
)


# ---------------------------------------------------------------- formatting
def _missing(x) -> bool:
    return x is None or x is pd.NA or (isinstance(x, float) and math.isnan(x))


def fmt_pct(x, digits=0) -> str:
    return "n/a" if _missing(x) else f"{x * 100:.{digits}f}%"


def fmt_pp(x) -> str:
    return "n/a" if _missing(x) else f"{x:+.1f} points"


def fmt_q(x) -> str:
    if _missing(x):
        return "n/a"
    return "<0.001" if x < 0.001 else f"{x:.3f}"


def fmt_num(x, digits=1) -> str:
    return "n/a" if _missing(x) else f"{x:.{digits}f}"


def fmt_int(x) -> str:
    return "n/a" if _missing(x) else f"{int(x):,}"


def plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def unique_slugs(names) -> dict:
    slugs = {name: slugify(name) for name in names}
    if any(not s for s in slugs.values()) or len(set(slugs.values())) != len(slugs):
        raise ValueError("page names do not map to unique, non-empty file names")
    return slugs


def _clean(mapping) -> dict:
    return {k: (None if _missing(v) else (v.item() if hasattr(v, "item") else v)) for k, v in dict(mapping).items()}


def _posthoc_date(label: str) -> str:
    found = re.search(r"added (\d{4}-\d{2}-\d{2})", label)
    return found.group(1) if found else "date not recorded"


def _row_for(frame: pd.DataFrame, value: str, key: str = "region"):
    hit = frame[frame[key] == value]
    return _clean(hit.iloc[0]) if len(hit) else None


# ---------------------------------------------------------------- regions
def region_sentence(row: dict) -> str:
    return (f"Of {fmt_int(row['n'])} comparable cases in {row['region']}, {fmt_int(row['observed_grants'])} were "
            f"granted; about {fmt_num(row['expected_grants'])} would be expected from the other regions' rates for "
            f"the same offense type and bail type.")


def _check(name, tested, n, q, flagged, direction) -> dict:
    return {
        "name": name, "tested": bool(tested), "n": fmt_int(n), "q": fmt_q(q), "flagged": bool(flagged),
        "direction": DIRECTION_PHRASE.get(direction, "n/a"),
    }


def stress_rows(art, region: str) -> list:
    rows = []
    era_date = _posthoc_date(art.era["label"])
    hit = _row_for(art.era_tests, region)
    rows.append({
        "name": "Decision era held fixed (before 2024 and 2024 onward)", "kind": f"Post hoc, {era_date}",
        "tested": hit is not None, "flagged": bool(hit and hit["flagged"]),
        "diff": fmt_pp(hit["diff_pp"]) if hit else "n/a", "q": fmt_q(hit["q"]) if hit else "n/a",
    })
    q_date = _posthoc_date(art.quality["label"])
    for key, title in STRESS_TESTS:
        block = art.quality[key]
        hit = next((_clean(r) for r in block["regions"] if r["region"] == region), None)
        rows.append({
            "name": title, "kind": f"Post hoc, {q_date}", "tested": hit is not None,
            "flagged": bool(hit and hit["flagged"]),
            "diff": fmt_pp(hit["diff_pp"]) if hit else "n/a", "q": fmt_q(hit["q"]) if hit else "n/a",
        })
    return rows


def case_references(art, region: str, status: str) -> list:
    ids = art.report["findings"]["cases_in_flagged_regions"].get(status, {}).get(region, [])
    table = art.cases[art.cases["case_id"].isin(ids)].sort_values("case_id")
    out = []
    for r in table.itertuples(index=False):
        year = "unknown" if _missing(r.decision_year) else str(int(r.decision_year))
        out.append({"case_id": r.case_id, "court": r.court, "year": year, "group": r.group})
    return out


def region_view(art, region: str, slugs: dict) -> dict:
    row = _row_for(art.regions, region)
    status = row["status"]
    peeled = row["reference_excluded"]
    view = {
        "name": region, "slug": slugs[region], "n": fmt_int(row["n"]),
        "observed_grants": fmt_int(row["observed_grants"]), "expected_grants": fmt_num(row["expected_grants"]),
        "observed_rate": fmt_pct(row["observed_rate"], 1), "expected_rate": fmt_pct(row["expected_rate"], 1),
        "diff": fmt_pp(row["diff_pp"]), "direction": DIRECTION_PHRASE.get(row["direction"], "n/a"),
        "p": fmt_q(row["p"]), "q": fmt_q(row["q"]), "status": status, "status_phrase": STATUS_PHRASE[status],
        "status_short": STATUS_SHORT[status], "sentence": region_sentence(row),
        "peeling": (f"The reference was recomputed {int(row['passes'])} time(s)"
                    + (f"; regions left out of the reference: {peeled}." if peeled else ".")),
        "checks": [
            _check("Main analysis (offense type x bail type)", True, row["n"], row["q"], row["flagged"],
                   row["direction"]),
            _check("Punishment-tier groups", row["tier_tested"], row["tier_n"], row["tier_q"], row["tier_flagged"],
                   row["tier_direction"]),
            _check("Criminal-history groups", row["history_tested"], None, row["history_q"],
                   row["history_flagged"], row["history_direction"]),
        ],
        "stress": stress_rows(art, region),
        "cases": case_references(art, region, status) if status in ("robust", "sensitive") else None,
    }
    return view


def regions_index_view(art, slugs: dict) -> dict:
    tested = [region_view(art, name, slugs) for name in sorted(art.regions["region"])]
    eligible = art.cases[art.cases["eligible"]]
    counts = eligible["region"].value_counts()
    untested = [{"name": name, "n": fmt_int(counts.get(name, 0))}
                for name in sorted(art.report["insufficient_regions"])]
    return {"tested": tested, "untested": untested, "min_cases": art.report["config"]["min_region_cases"]}


# ---------------------------------------------------------------- groups
def group_view(art, name: str, slugs: dict, region_slugs: dict) -> dict:
    row = _row_for(art.group_overview, name, "group")
    eligible = art.cases[art.cases["eligible"] & (art.cases["group"] == name)]
    counts = eligible["region"].value_counts()
    return {
        "name": name, "slug": slugs[name], "n": fmt_int(row["n"]), "grants": fmt_int(row["grants"]),
        "denials": fmt_int(row["denials"]), "grant_rate": fmt_pct(row["grant_rate"], 1),
        "regions": fmt_int(row["regions"]), "status": row["status"],
        "status_phrase": GROUP_STATUS_PHRASE.get(row["status"], row["status"]),
        "by_region": [{"name": r, "slug": region_slugs.get(r), "n": fmt_int(counts[r])} for r in sorted(counts.index)],
    }


def groups_index_view(art, slugs: dict, region_slugs: dict) -> dict:
    groups = [group_view(art, name, slugs, region_slugs) for name in sorted(art.group_overview["group"])]
    return {"groups": groups, "n_insufficient": art.report["groups"]["n_insufficient"]}


# ---------------------------------------------------------------- findings
def findings_view(art, slugs: dict) -> dict:
    status_order = {"robust": 0, "sensitive": 1}
    flagged = sorted((r for r in art.regions.itertuples(index=False) if r.status in status_order),
                     key=lambda r: (status_order[r.status], r.region))
    items = [region_view(art, r.region, slugs) for r in flagged]
    flagged_names = {i["name"] for i in items}
    later = []
    for region in sorted(art.regions["region"]):
        if region in flagged_names:
            continue
        for key, title in STRESS_TESTS:
            hit = next((_clean(r) for r in art.quality[key]["regions"] if r["region"] == region), None)
            if hit and hit["flagged"]:
                later.append({"name": region, "slug": slugs[region], "test": title, "diff": fmt_pp(hit["diff_pp"]),
                              "q": fmt_q(hit["q"]), "direction": DIRECTION_PHRASE.get(hit["direction"], "n/a"),
                              "date": _posthoc_date(art.quality["label"])})
        hit = _row_for(art.era_tests, region)
        if hit and hit["flagged"]:
            later.append({"name": region, "slug": slugs[region], "test": "Decision era held fixed",
                          "diff": fmt_pp(hit["diff_pp"]), "q": fmt_q(hit["q"]),
                          "direction": DIRECTION_PHRASE.get(hit["direction"], "n/a"),
                          "date": _posthoc_date(art.era["label"])})
    return {"flagged": items, "later": later, "n_robust": sum(1 for r in flagged if r.status == "robust")}


# ---------------------------------------------------------------- scorecard
def _power_rows(power: dict) -> list:
    rows = []
    for key in sorted(power["drops"], key=float):
        v = power["drops"][key]
        rows.append({
            "points": f"{float(key) * 100:.0f}", "main": fmt_pct(v["main_power"]), "robust": fmt_pct(v["robust_power"]),
            "main_width": round(v["main_power"] * 100, 1), "robust_width": round(v["robust_power"] * 100, 1),
        })
    return rows


def _power_by_region(art) -> dict:
    drops = sorted(art.report["power"]["drops"], key=float)
    sizes = dict(zip(art.regions["region"], art.regions["n"]))
    rows = []
    for region in sorted(sizes):
        cells = []
        for key in drops:
            cell = art.report["power"]["drops"][key]["per_region"].get(region)
            cells.append("n/a" if cell is None else f"{fmt_pct(cell['robust'])} of {int(cell['trials'])}")
        rows.append({"name": region, "n": fmt_int(sizes[region]), "cells": cells})
    return {"heads": [f"{float(k) * 100:.0f}-point drop" for k in drops], "rows": rows}


def _caveat_text(text: str) -> str:
    # The stored caveat points at a JSON key; point at the table on the page instead.
    return (text.replace("see power.drops.*.per_region", "see the table by region on this page")
            .replace("(see tier_unknown_by_crime_type)", "(see the Method page)"))


def _external_rows(art) -> list:
    if art.external is None:
        return []
    la = art.external.report["label_audit"]
    return [{
        "check": "Outcome labels in the external dataset (third-party IBPS copy)",
        "measured": (f"{la['correct']} of {la['n']} clearly correct ({la['arguable']} arguable, {la['wrong']} "
                     f"wrong), read against the extracted reasoning"),
        "bar": f"At least {la['min_correct']} of {la['n']}",
        "verdict": "passed" if la.get("reliable") else "failed", "recorded": f"External check, {la['read_on']}",
    }]


def scorecard_view(art) -> dict:
    report = art.report
    clf, rep, cal, big, tri, eight, sel = (C.PHASE2_CLASSIFIER, C.PHASE2B_REPRESENTATIONS, C.CALIBRATION, C.LARGER_DATA,
                                           C.THREE_COURTS, C.EIGHT_COURTS, C.SELECTION_CHECK)
    jh, four, agent, rerun = C.JHARKHAND_RULE, C.FOUR_COURTS, C.AGENT_REVIEW, C.AGENT_LABELS_AUDIT
    gs, sf = C.GAP_SENSITIVITY, C.SECTION_FIX
    four_now, gs_now, eight_now = C.FOUR_COURTS_CURRENT, C.GAP_SENSITIVITY_CURRENT, C.EIGHT_COURTS_CURRENT
    ladder_gates = make_verdict(C.LADDER_ASSESSMENT["numerical_gate"], C.LADDER_ASSESSMENT["data_validity_gate"],
                                ["see the versioned assessment of the ladder"])
    clf_pass = (clf["model_macro_f1"] >= clf["min_macro_f1"]
                and clf["baseline_macro_f1"] - clf["model_macro_f1"] <= clf["max_below_baseline"])
    lift_pass = max(rep["base_lift"], rep["tfidf_svd_lift"]) >= rep["min_lift"]
    checkable = int(art.annotation_summary["checkable"].sum())
    consistent = int(art.annotation_summary["consistent"].sum())
    power = _power_rows(art.report["power"])
    null = report["power"]["null"]
    trials = report["power"]["trials"]
    review = RANDOM_SAMPLE
    exc = art.exclusions
    robust, sensitive = report["findings"]["robust"], report["findings"]["sensitive"]

    rows = [
        {"check": "Fine-tuned outcome classifier against a simple bag-of-words baseline",
         "measured": f"Macro-F1 {clf['model_macro_f1']:.3f} against {clf['baseline_macro_f1']:.3f} for the baseline",
         "bar": f"At least {clf['min_macro_f1']:.2f}, and within {clf['max_below_baseline']:.2f} of the baseline",
         "verdict": "passed" if clf_pass else "failed",
         "recorded": f"Phase 2, {clf['recorded']}"},
        {"check": "Outcome-blind text embeddings recover offense-section structure",
         "measured": f"Section lift {rep['base_lift']:.3f} (base model), {rep['tfidf_svd_lift']:.3f} (bag-of-words)",
         "bar": f"At least {rep['min_lift']:.1f}", "verdict": "passed" if lift_pass else "failed",
         "recorded": f"Phase 2b, {rep['recorded']}"},
        {"check": "Crime-type labels match the facts of the case",
         "measured": (f"{review['correct']} of {review['n']} correct in a random sample ({review['arguable']} "
                      f"arguable, {review['wrong']} wrong); {len(CLEAR_LABEL_ERRORS)} clear errors and "
                      f"{len(ARGUABLE_LABELS)} arguable labels among {MISMATCHES_REVIEWED} cross-check mismatches"),
         "bar": "None set in advance", "verdict": "info", "recorded": "Post hoc, 2026-10-12"},
        {"check": "Labels agree with the cited law sections (cross-check)",
         "measured": (f"{consistent:,} of {checkable:,} checkable cases consistent "
                      f"({fmt_pct(consistent / checkable if checkable else None, 1)})"),
         "bar": "None set in advance", "verdict": "info", "recorded": "Phase 3 run"},
        {"check": "Cases used by the audit",
         "measured": f"{exc['eligible']:,} of {exc['total']:,} ({fmt_pct(exc['eligible'] / exc['total'])})",
         "bar": "Rules fixed in advance", "verdict": "info", "recorded": "Phase 3 run"},
        {"check": "Chance of confirming a real regional gap (headline finding)",
         "measured": "; ".join(f"{p['points']}-point gap: {p['robust']}" for p in power),
         "bar": "None set in advance", "verdict": "info", "recorded": "Phase 3 run, synthetic outcomes"},
        {"check": "False flags when there is no real gap",
         "measured": (f"Main analysis flagged a region in {fmt_pct(null['any_main_flag_rate'])} of {trials} trials; "
                      f"headline finding in {fmt_pct(null['any_robust_flag_rate'])}"),
         "bar": f"Nominal threshold q = {report['config']['q']}; no pass mark was set",
         "verdict": "info", "recorded": "Phase 3 run, synthetic outcomes"},
        {"check": "Headline findings",
         "measured": (f"{plural(len(robust), 'headline finding', 'headline findings')}; "
                      f"{plural(len(sensitive), 'signal', 'signals')} not confirmed"),
         "bar": "Flagged and confirmed by two further analyses", "verdict": "info",
         "recorded": "Phase 3 run (pre-registered)"},
        *_external_rows(art),
        {"check": "Calibration of the outcome classifier's confidence",
         "measured": (f"Brier score {cal['baseline_brier']:.3f} and calibration error {cal['baseline_ece']:.3f} for the "
                      f"recalibrated bag-of-words model on 200 held-out cases"),
         "bar": "None set in advance", "verdict": "info", "recorded": f"Decision-model experiment, {cal['recorded']}"},
        {"check": "An open decision model trained for calibrated confidence improves on that baseline",
         "measured": (f"Fine-tuned model Brier score {cal['laya_ft_brier']:.3f}, "
                      f"{abs(cal['laya_ft_difference']):.3f} worse than the baseline; the interval excludes zero"),
         "bar": f"Brier score at least {cal['min_brier_improvement']:.2f} better than the baseline",
         "verdict": "failed", "recorded": f"Decision-model experiment, {cal['recorded']}"},
        {"check": "Larger data set: High Court orders from the AWS Open Data release",
         "measured": (f"{big['eligible_orders']:,} eligible orders from {big['courts']} courts, a sample of "
                      f"{big['sampled_orders']:,} of {big['labelled_orders']:,} orders with an explicit granted or denied "
                      f"outcome; outcome labels not hand-checked"),
         "bar": "None set in advance", "verdict": "info", "recorded": f"Larger data, {big['recorded']}"},
        {"check": "Hand check of the larger data set's outcome labels",
         "measured": (f"Not done yet. An automated reading of the end of the order agreed with the label in "
                      f"{big['automated_agreement'] * 100:.1f}% of the {big['automated_called']} orders it could read; "
                      f"this is not the hand check"),
         "bar": "At least 90% correct in each included court", "verdict": "not_measured",
         "recorded": f"Larger data, {big['recorded']}"},
        {"check": "Regional audit method on the larger data set",
         "measured": (f"All {big['courts']} courts were flagged in the first pass, so no comparison group remained and "
                      f"the method gave no result; a diagnostic run only"),
         "bar": "Method fixed in advance for Bail1200", "verdict": "info", "recorded": f"Larger data, {big['recorded']}"},
        {"check": "Court grant rates adjusted for offense type and bail type (eight-court sample, superseded)",
         "measured": (f"Adjusted rates run from {big['adjusted_low'] * 100:.1f}% to {big['adjusted_high'] * 100:.1f}%; "
                      f"spread {big['spread_points']:.1f} points (interval {big['spread_low']:.1f} to "
                      f"{big['spread_high']:.1f}). Kerala's bail type was mis-coded in this run, so it is superseded "
                      f"and should not be used; a description, not a finding of inconsistency"),
         "bar": "Descriptive; no pass mark", "verdict": "info", "recorded": f"Larger data, {big['recorded']}"},
        {"check": "Model reading of the outcome labels in three courts (Allahabad, Kerala, Uttarakhand)",
         "measured": (f"A model reader matched the label on {tri['read_correct']} of {tri['read_n']} sampled orders "
                      f"({tri['read_accuracy'] * 100:.1f}%); a second model reader confirmed {tri['second_reader_confirmed']} of "
                      f"{tri['second_reader_n']} orders it re-read blind. No person has read these orders: "
                      f"model-validated (owner-delegated), not hand-checked. The other five courts were read the same way later "
                      f"(see the eight-court rows below)"),
         "bar": "At least 90% correct in each class (amended 2026-10-27 to allow model readers)", "verdict": "info",
         "recorded": f"Larger data, {tri['recorded']}"},
        {"check": "Court grant rates adjusted for offense type and bail type (three courts with checked labels)",
         "measured": (f"Adjusted rates run from {tri['adjusted_low'] * 100:.1f}% to {tri['adjusted_high'] * 100:.1f}%; gap "
                      f"{tri['spread_points']:.1f} points (interval {tri['spread_low']:.1f} to {tri['spread_high']:.1f}; "
                      f"{tri['year_spread_low']:.1f} to {tri['year_spread_high']:.1f} if whole years vary), "
                      f"{tri['strict_spread_points']:.1f} points with Kerala's bail type read strictly. Kerala's bail type had "
                      f"to be read from the order text. A description, not a finding of inconsistency"),
         "bar": "Descriptive; no pass mark", "verdict": "info", "recorded": f"Larger data, {tri['recorded']}"},
        {"check": "Jharkhand wording \"Bail\" read as granted (fresh sample)",
         "measured": (f"{jh['granted']} of {jh['sample_n']} randomly drawn Jharkhand orders with this wording were read as granted "
                      f"(lower bound {jh['wilson_low'] * 100:.1f}%); a second model reader confirmed "
                      f"{jh['second_reader_agree']} of {jh['second_reader_n']} it re-read. The other {jh['single_reader_only']} "
                      f"were read by one model only. The wording is therefore labelled granted for every Jharkhand order that "
                      f"carries it, raising the share of Jharkhand orders with an outcome from "
                      f"{jh['recorded_share_before'] * 100:.0f}% to {jh['recorded_share_after'] * 100:.0f}%; no person has read "
                      f"these orders: rule-recovered, model-validated (owner-delegated), not hand-checked"),
         "bar": "At least 95% granted, lower bound at least 90%, at most 2 denied, second reader at least 18 of 20 "
                "(fixed 2026-11-02)", "verdict": "info", "recorded": f"Larger data, {jh['recorded']}"},
        {"check": "Court grant rates adjusted for offense type and bail type (four courts, current section reader)",
         "measured": (f"{four_now['orders']:,} eligible orders. Adjusted rates run from {four_now['adjusted_low'] * 100:.1f}% to "
                      f"{four_now['adjusted_high'] * 100:.1f}%; gap {four_now['spread_points']:.1f} points (sampling interval "
                      f"{four_now['spread_low']:.1f} to {four_now['spread_high']:.1f}, which holds the labels, cell sizes and reference "
                      f"weights fixed and does not cover label, extraction or selection error; {four_now['year_spread_low']:.1f} to "
                      f"{four_now['year_spread_high']:.1f} if whole years vary), {four_now['strict_spread_points']:.1f} points with "
                      f"Kerala's bail type read strictly. Allahabad, Kerala, Uttarakhand and Jharkhand. Orders with a cancellation cue in "
                      f"the heading, or a heading that could not be read, are left out; that screen is rule-based and not validated, and other "
                      f"proceedings are not detected. This is the current figure on every page; the earlier section reader's figure is in the "
                      f"next row. A description, not a finding of inconsistency"),
         "bar": "Descriptive; no pass mark", "verdict": "info", "recorded": f"Larger data, {four_now['recorded']}"},
        {"check": "Court grant rates adjusted for offense type and bail type (four courts, earlier section reader)",
         "measured": (f"Adjusted rates run from {four['adjusted_low'] * 100:.1f}% to {four['adjusted_high'] * 100:.1f}%; gap "
                      f"{four['spread_points']:.1f} points (interval {four['spread_low']:.1f} to {four['spread_high']:.1f}; "
                      f"{four['year_spread_low']:.1f} to {four['year_spread_high']:.1f} if whole years vary), "
                      f"{four['strict_spread_points']:.1f} points with Kerala's bail type read strictly. Allahabad, Kerala, "
                      f"Uttarakhand and Jharkhand; each has a recorded or rule-recovered outcome for at least 72% of its "
                      f"orders. A description, not a finding of inconsistency"),
         "bar": "Descriptive; no pass mark", "verdict": "info", "recorded": f"Larger data, {four['recorded']}"},
        {"check": "How much the four-court gap depends on the adjustment (current section reader, post hoc)",
         "measured": (f"The same variants, unchanged, run once on the current table: the gap runs from {gs_now['range_low']:.1f} to "
                      f"{gs_now['range_high']:.1f} points; the headline {four_now['spread_points']:.1f} is one point in that range. "
                      f"It is a range of assumptions, not a confidence interval. Allahabad is highest and Kerala lowest under the "
                      f"ordinary reference mixes, but counting Jharkhand on recorded outcomes alone ({gs_now['jharkhand_recorded_only']:.1f}%), or "
                      f"if only 90% of its \"Bail\" orders were granted ({gs_now['jharkhand_at_90']:.1f}%), Jharkhand is the lowest court. "
                      f"The size of the gap depends on how it is adjusted; a description, not a finding of inconsistency"),
         "bar": "Variants fixed in advance; no pass mark", "verdict": "info", "recorded": f"Larger data, {gs_now['recorded']}"},
        {"check": "How much the four-court gap depends on the adjustment (earlier section reader, post hoc)",
         "measured": (f"With other reasonable adjustments, fixed before the run, the gap runs from {gs['range_low']:.1f} to "
                      f"{gs['range_high']:.1f} points; the headline {four['spread_points']:.1f} is one point in that range. "
                      f"Jharkhand is the weak point: on recorded outcomes alone its rate is {gs['jharkhand_recorded_only']:.1f}%, "
                      f"and if only 90% of its \"Bail\" orders were granted it is {gs['jharkhand_at_90']:.1f}%. "
                      f"The size of the gap depends on how it is adjusted; a description, not a finding of inconsistency"),
         "bar": "Variants fixed in advance; no pass mark", "verdict": "info", "recorded": f"Larger data, {gs['recorded']}"},
        {"check": "Section-reader fix and rerun of the four courts (post hoc)",
         "measured": (f"The reader missed the main offense in lists such as \"302 r/w 34\". After the fix, one rerun moved the gap "
                      f"from {sf['gap_before']:.1f} to {sf['gap_after']:.1f} points "
                      f"({sf['strict_before']:.1f} to {sf['strict_after']:.1f} with Kerala's bail type read strictly), and the "
                      f"order of the courts did not change. The moves are {sf['main_shift']:.2f} and {sf['strict_shift']:.2f} points, "
                      f"both under the {sf['line_points']:.1f}-point line fixed "
                      f"beforehand. That line only judged whether the headline was stable; by a dated amendment of 2026-11-11 the "
                      f"corrected reader is the current one on every page, and the earlier figures are kept as the record"),
         "bar": f"Gap shift under {sf['line_points']:.1f} points and the same court order (fixed 2026-11-06)",
         "verdict": "info", "recorded": f"Larger data, {sf['recorded']}"},
        {"check": "Court grant rates adjusted for offense type and bail type (eight courts, current section reader, not comparable)",
         "measured": (f"Adjusted rates run from {eight_now['adjusted_low'] * 100:.1f}% to {eight_now['adjusted_high'] * 100:.1f}%; gap "
                      f"{eight_now['spread_points']:.1f} points (interval {eight_now['spread_low']:.1f} to {eight_now['spread_high']:.1f}; "
                      f"{eight_now['year_spread_low']:.1f} to {eight_now['year_spread_high']:.1f} if whole years vary). Not comparable: "
                      f"only {eight_now['labelled_low'] * 100:.0f}% of one court's orders carry a recorded outcome, against "
                      f"{eight_now['labelled_high'] * 100:.0f}% in another, and the orders without one can differ. Correcting the "
                      f"section reader does not change that. The gap is not a difference between courts"),
         "bar": "Descriptive; no pass mark", "verdict": "info", "recorded": f"Larger data, {eight_now['recorded']}"},
        {"check": "Court grant rates adjusted for offense type and bail type (eight courts, earlier section reader, not comparable)",
         "measured": (f"Adjusted rates run from {eight['adjusted_low'] * 100:.1f}% to {eight['adjusted_high'] * 100:.1f}%; gap "
                      f"{eight['spread_points']:.1f} points (interval {eight['spread_low']:.1f} to {eight['spread_high']:.1f}; "
                      f"{eight['year_spread_low']:.1f} to {eight['year_spread_high']:.1f} if whole years vary). Not comparable: "
                      f"only {eight['labelled_low'] * 100:.0f}% of one court's orders carry a recorded outcome, against "
                      f"{eight['labelled_high'] * 100:.0f}% in another, and the orders without one can differ. The gap is "
                      f"not a difference between courts"),
         "bar": "Descriptive; no pass mark", "verdict": "info", "recorded": f"Larger data, {eight['recorded']}"},
        {"check": "Orders without a recorded outcome, sampled (eight courts, crude rates)",
         "measured": (f"A random sample of {sel['sampled_orders']} such orders was read by a model reader; a second model "
                      f"reader agreed on {sel['second_reader_agree']} of {sel['second_reader_n']} it re-read. Counting them "
                      f"moves single courts by up to {sel['largest_move_points']} points in both directions, but the three "
                      f"courts with checked labels by only {sel['three_court_move_low']:.1f} to {sel['three_court_move_high']:.1f}. "
                      f"The gap between the highest and lowest court is {sel['spread_recorded_points']:.1f} points on "
                      f"recorded orders and {sel['spread_corrected_points']:.1f} once the sampled orders are counted, so "
                      f"missing outcomes alone do not explain the gap. Crude rates, not adjusted for offense type; no person "
                      f"has read these orders: model-validated (owner-delegated), not hand-checked"),
         "bar": "Reader agreement at least 90% (else indicative only)", "verdict": "info",
         "recorded": f"Larger data, {sel['recorded']}"},
        {"check": "Text of an order adds to court and offense type in a classifier (larger data set)",
         "measured": (f"Macro-F1 {big['ladder_text_f1']:.3f} against {big['ladder_structured_f1']:.3f} without the "
                      f"text (historical scores, unchanged; validity assessed {C.LADDER_ASSESSMENT['recorded']}). Numerical gate: {'met' if ladder_gates['numerical_gate'] else 'not met'}. "
                      f"Data-validity gate: {'met' if ladder_gates['data_validity_gate'] else 'not met'}, because the order text "
                      f"states its own outcome (end-of-order control {big['ladder_tail_f1']:.3f}). "
                      f"Claim allowed: {'yes' if ladder_gates['claim_allowed'] else 'no'}"),
         "bar": "At least 0.02 higher macro-F1, interval above zero, no worse Brier score; and an evaluation that supports its interpretation",
         "verdict": "passed" if ladder_gates["claim_allowed"] else "failed",
         "recorded": f"Larger data, {big['recorded']}"},
        {"check": "Independent agent review of 30 orders and the 48 mismatches (owner-delegated)",
         "measured": (f"A separate model agreed with the earlier model labels on {agent['orders_agree']} of {agent['orders_n']} "
                      f"orders, including {agent['jharkhand_early_agree']} of {agent['jharkhand_early_n']} early Jharkhand \"Bail\" "
                      f"orders. Of the {agent['mismatch_n']} crime-type mismatches it called {agent['mismatch_ok']} fitting, "
                      f"{agent['mismatch_wrong']} wrong and {agent['mismatch_arguable']} arguable, against 6 clear errors in the "
                      f"earlier review. All readers are Claude models and no person has read these "
                      f"orders: agent-reviewed, not hand-checked"),
         "bar": "At least 27 of 30, and 9 of 10 early Jharkhand orders; mismatch counts have no pass mark", "verdict": "info",
         "recorded": f"Larger data, {agent['recorded']}"},
        {"check": "Regional audit rerun without the labels the agent review called wrong (post hoc)",
         "measured": (f"{rerun['excluded']} of {rerun['eligible']:,} eligible cases removed, all in tested regions. No region "
                      f"meets the headline standard ({rerun['robust']} robust). Punjab stays flagged but not confirmed (q "
                      f"{rerun['punjab_q_main']:.3f} in the main run, {rerun['punjab_q_run']:.3f} here). Maharashtra crosses the "
                      f"{rerun['q_threshold']:.2f} line and is flagged but not confirmed (q {rerun['maharashtra_q_main']:.3f} in "
                      f"the main run, {rerun['maharashtra_q_six']:.3f} without the 6 clear errors, {rerun['maharashtra_q_run']:.3f} "
                      f"here), so its status depends on these labels. The labels come from one model's review of the 48 "
                      f"mismatches, not a random sample, and no person has read these cases. The main result is unchanged"),
         "bar": "Descriptive; no pass mark; changes no status", "verdict": "info",
         "recorded": f"Post hoc, {rerun['recorded']}"},
        {"check": "Owner's manual review of the cross-check mismatches (TRD section 5)",
         "measured": "Done" if C.OWNER_REVIEW["done"] else "Not done yet", "bar": "Required before wider use",
         "verdict": "info" if C.OWNER_REVIEW["done"] else "not_measured", "recorded": "-"},
    ]
    for row in rows:
        row["verdict_label"] = VERDICT_LABEL[row["verdict"]]

    mid = min(power, key=lambda p: abs(float(p["points"]) - 20)) if power else None
    if robust:
        headline = (f"{plural(len(robust), 'region', 'regions')} met the pre-registered standard for a headline "
                    f"finding: {', '.join(robust)}.")
    else:
        headline = "No region met the pre-registered standard for a headline finding."
    if sensitive:
        headline += (f" {plural(len(sensitive), 'signal was', 'signals were')} flagged but not confirmed: "
                     f"{', '.join(sensitive)}.")
    limit = ("" if mid is None else
             f"A {mid['points']}-point gap in one region would have been confirmed as a headline finding in about "
             f"{mid['robust']} of simulated trials, so finding nothing does not show the courts are consistent.")
    return {
        "headline": headline, "limit": limit, "rows": rows, "power": power, "n_robust": len(robust),
        "exclusions": [{"label": EXCLUSION_LABEL.get(k, k.replace("_", " ")), "n": fmt_int(v)}
                       for k, v in exc["excluded"].items()],
        "eligible": fmt_int(exc["eligible"]), "total": fmt_int(exc["total"]),
        "caveats": [_caveat_text(c) for c in report["caveats"]], "unadjusted": list(C.UNADJUSTED_FACTORS),
        "power_by_region": _power_by_region(art),
    }


# ---------------------------------------------------------------- method
def method_view(art) -> dict:
    cfg = art.report["config"]
    config = [{"key": k, "value": ", ".join(str(x) for x in v) if isinstance(v, list) else str(v)}
              for k, v in cfg.items()]
    ann = [{"crime_type": r.crime_type, "n": fmt_int(r.n), "checkable": fmt_int(r.checkable),
            "share": fmt_pct(r.share_consistent, 1)} for r in art.annotation_summary.itertuples(index=False)]
    return {
        "config": config, "annotation": ann,
        "not_checked": list(art.report["annotation"]["not_checked_crime_types"]),
        "mismatches": art.report["annotation"]["mismatch_count"],
        "tier_dropped": fmt_int(art.report["tier_dropped"]),
        "tier_unknown": [{"crime_type": k, "n": fmt_int(v)}
                         for k, v in sorted(art.report["tier_unknown_by_crime_type"].items(), key=lambda kv: -kv[1])],
        "exclusions": [{"label": EXCLUSION_LABEL.get(k, k.replace("_", " ")), "n": fmt_int(v)}
                       for k, v in art.exclusions["excluded"].items()],
        "eligible": fmt_int(art.exclusions["eligible"]), "total": fmt_int(art.exclusions["total"]),
        "posthoc": [
            {"title": "Decision-era stratum", "date": _posthoc_date(art.era["label"]), "file": "posthoc_era.json"},
            {"title": "Data-quality checks (label errors, new-code cases, Narcotics quantity)",
             "date": _posthoc_date(art.quality["label"]), "file": "posthoc_quality.json"},
            {"title": "Audit rerun without the 16 labels the delegated agent review called wrong",
             "date": C.AGENT_LABELS_AUDIT["recorded"], "file": "posthoc_agent_labels.json"},
        ],
        "history": [
            {"phase": "Phase 2", "date": C.PHASE2_CLASSIFIER["recorded"], "source": C.PHASE2_CLASSIFIER["source"]},
            {"phase": "Phase 2b", "date": C.PHASE2B_REPRESENTATIONS["recorded"],
             "source": C.PHASE2B_REPRESENTATIONS["source"]},
        ],
        "data_hash": art.report["data_sha256"],
        "data_hash_short": art.report["data_sha256"][:16],
    }


# ---------------------------------------------------------------- external check
EXTERNAL_STATUS_PHRASE = {
    "robust": "Meets the headline rule",
    "below minimum gap": "Flagged, but the gap is under the minimum for a headline finding",
    "sensitive": "Signal, not confirmed: flagged by the main analysis but not confirmed by every check",
    "untestable": "Could not be fully checked: too few cases for a sensitivity analysis",
    "not flagged": "No difference detected at the pre-set threshold. This is not evidence of consistency.",
}
EXTERNAL_STATUS_SHORT = {
    "robust": "Meets headline rule", "below minimum gap": "Gap under minimum", "sensitive": "Signal, not confirmed",
    "untestable": "Could not be fully checked", "not flagged": "No difference detected",
}


def external_view(art) -> dict:
    ext = art.external
    report = ext.report
    la = report["label_audit"]
    blocked = la.get("reliable") is not True
    cfg = report["config"]
    courts = []
    for r in (_clean(row) for _, row in ext.courts.sort_values("region").iterrows()):
        status = r["status"]
        phrase = EXTERNAL_STATUS_PHRASE[status]
        if status == "robust" and blocked:
            phrase = phrase.rstrip(".") + ", but headline findings are blocked by the label audit"
        phrase = phrase.rstrip(".") + "."
        courts.append({
            "name": r["region"], "n": fmt_int(r["n"]), "observed_rate": fmt_pct(r["observed_rate"], 1),
            "expected_rate": fmt_pct(r["expected_rate"], 1), "diff": fmt_pp(r["diff_pp"]),
            "direction": DIRECTION_PHRASE.get(r["direction"], "n/a"), "q": fmt_q(r["q"]), "status": status,
            "status_short": ("Meets rule, blocked by labels" if status == "robust" and blocked
                             else EXTERNAL_STATUS_SHORT[status]),
            "status_phrase": phrase,
            "reference": ("all other courts" if not r["reference_excluded"]
                          else f"other courts except {str(r['reference_excluded']).replace(';', ', ')}"),
            "checks": [{"name": name, "tested": bool(r[f"{key}_tested"]), "q": fmt_q(r[f"{key}_q"]),
                        "flagged": bool(r[f"{key}_flagged"])}
                       for name, key in (("Punishment-tier groups", "tier"), ("Prior-record groups", "history"),
                                         ("Filing-year groups", "year"))],
        })
    headline = report["findings"]["headline"]
    return {
        "headline": (f"Headline finding: {', '.join(headline)}." if headline
                     else "No court is reported as a headline finding."),
        "blocked_reason": (la["reason"][:1].upper() + la["reason"][1:] + ".") if la.get("reason") else None,
        "label": {"n": la["n"], "correct": la["correct"], "arguable": la["arguable"], "wrong": la["wrong"],
                  "min_correct": la["min_correct"], "read_on": la["read_on"], "passed": not blocked},
        "min_gap": f"{cfg['min_gap_pp']:.0f}", "eligible": fmt_int(report["counts"]["eligible"]),
        "total": fmt_int(report["counts"]["total"]),
        "exclusions": [{"label": k.replace("_", " "), "n": fmt_int(v)}
                       for k, v in report["counts"]["excluded"].items()],
        "courts": courts, "power": _power_rows(report["power"]),
        "null_main": fmt_pct(report["power"]["null"]["any_main_flag_rate"]),
        "null_robust": fmt_pct(report["power"]["null"]["any_robust_flag_rate"]),
        "trials": report["power"]["trials"], "caveats": list(report["caveats"]),
        "data_hash_short": report["data_sha256"][:16],
    }
