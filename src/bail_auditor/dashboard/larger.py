"""The larger-data section of the dashboard bundle: standardised court rates and the classifier ladder.

Reads the two saved result files, checks their shape and ranges, and keeps only aggregate numbers. The ladder's
top terms are dropped: they can contain personal names. The verdict wording is fixed here, not copied from input.
"""
import json
from pathlib import Path

from ..awsdata.inclusion import INCLUDES_UNKNOWN, POLICIES, SCREENED
from ..awsdata.verdict import VerdictError, load_assessment, make_verdict

MODELS = (
    ("A_court_only", "Court grant rate only"),
    ("B_structured", "Court, bail type, offense type, year"),
    ("C_text_plus_structured", "Start of the order text plus those"),
    ("T_tail_control", "End of the order text (leakage control)"),
)
METRICS = ("macro_f1", "brier", "ece", "accuracy")
COURT_FIELDS = ("court", "n", "n_in_support", "crude_rate", "adjusted_rate", "ci_low", "ci_high")
VERDICT = ("The bar set in advance was met numerically, but this is not valid evidence that the facts of an order "
           "determine its outcome: the end of the order, which states the outcome, is read almost perfectly, and the "
           "start of the order still carries decision wording. No fine-tuning was run.")
VERDICT_NOT_MET = "The bar set in advance was not met."
VERDICT_UNASSESSED = ("The bar set in advance was met numerically, but no validity assessment is recorded, so this is "
                      "not treated as evidence.")
VERDICT_ALLOWED = "The bar set in advance was met and the evaluation was assessed as supporting its interpretation."
NO_ASSESSMENT_REASON = "No validity assessment is recorded for this result, so no claim is allowed."


def _ladder_verdict(lad: dict, ladder_path, assessment_path) -> dict:
    """The three gates for the ladder. The numerical gate is the original result's; validity comes only from a versioned
    assessment that names that result by hash. With no assessment the claim is not allowed."""
    numerical = bool(lad.get("numerical_gate", lad.get("bar_met")))
    if assessment_path:
        doc = load_assessment(assessment_path, ladder_path)
        verdict = {k: doc[k] for k in ("numerical_gate", "data_validity_gate", "claim_allowed", "validity_reasons")}
        verdict["assessment_version"] = int(doc["assessment_version"])
    else:
        verdict = make_verdict(numerical, None, [NO_ASSESSMENT_REASON])
    if not verdict["numerical_gate"]:
        text = VERDICT_NOT_MET
    elif verdict["claim_allowed"]:
        text = VERDICT_ALLOWED
    elif verdict["data_validity_gate"] is None:
        text = VERDICT_UNASSESSED
    else:
        text = VERDICT
    return {**verdict, "verdict": text}
LABEL = ("Post hoc and descriptive. Four courts only. Outcome labels were read by two model readers on a sample of orders "
         "from each court. In Jharkhand about half of the orders carry the disposal wording \"Bail\" and are labelled granted "
         "by a rule that held on a fresh random sample (rule-recovered). No human has read these orders (model-validated, "
         "owner-delegated).")
LADDER_NOTE = ("This test used the earlier sample of nine courts (the eight above plus Rajasthan), before any outcome labels were checked. It is kept as a "
               "record of a result that does not hold up.")
WIDER_LABEL = ("All eight courts that passed the label check, shown for completeness. These rates are not comparable: in "
               "several of these courts most orders carry no recorded outcome (see the last column), and those orders can "
               "differ from the ones that do. Do not read the gap as a difference between courts. Jharkhand also appears in the "
               "comparison above, where its orders with the wording \"Bail\" are counted as granted; here only recorded outcomes "
               "are used.")
SELECTION_LABEL = ("Post hoc and descriptive. A random sample of each court's orders with no recorded outcome was read by a model "
                   "reader and used to estimate how many of those orders grant or deny bail. Crude court-wide rates only, "
                   "not adjusted for offense type; no human has read these orders, and a second model reader re-read a part of "
                   "the sample.")
SENSITIVITY_LABEL = ("The same comparison with Kerala's bail type read strictly: only orders that name anticipatory or "
                     "regular bail are used, and orders that name neither are left out.")


GAP_LABEL = ("Post hoc and descriptive. The same four-court gap recomputed with other reasonable adjustments, all fixed before "
             "the run. The headline figure is one point in this range, so the size of the gap depends on how it is adjusted. "
             "Rates are aggregate; nothing here describes an individual matter.")
REREAD_LABEL = ("Post hoc and descriptive. The reader that finds offense sections was found to miss the main offense when an "
                "auxiliary section follows \"read with\" or \"r/w\" (for example \"302 r/w 34\"). It was fixed under a dated "
                "amendment and the four courts' cached orders were reread once. The corrected reader is the current one on every "
                "page (dated amendment of 2026-11-11), so the figures above use it. This panel keeps the earlier reader's figures "
                "as the record of the change.")


class LargerError(Exception):
    """A larger-data result file is missing fields or holds impossible numbers."""


def _load(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _rate(value, where):
    if not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise LargerError(f"{where}: {value!r} is not a rate between 0 and 1")
    return float(value)


def _courts(std: dict, require_cluster: bool) -> list:
    courts = []
    for row in std.get("table", []):
        missing = [f for f in COURT_FIELDS if f not in row]
        if missing:
            raise LargerError(f"court row missing {missing}")
        if not 0 <= row["n_in_support"] <= row["n"] or row["n"] <= 0:
            raise LargerError(f"{row['court']}: case counts are inconsistent")
        rates = {k: _rate(row[k], f"{row['court']}/{k}") for k in ("crude_rate", "adjusted_rate", "ci_low", "ci_high")}
        if not rates["ci_low"] <= rates["adjusted_rate"] <= rates["ci_high"]:
            raise LargerError(f"{row['court']}: adjusted rate outside its interval")
        item = {"name": str(row["court"]), "n": int(row["n"]), "n_in_support": int(row["n_in_support"]),
                "share_in_support": row["n_in_support"] / row["n"], **rates}
        if "labelled_share" in row and row["labelled_share"] is not None:
            item["labelled_share"] = _rate(row["labelled_share"], f"{row['court']}/labelled_share")
        if require_cluster:
            if "cluster_ci_low" not in row or "cluster_ci_high" not in row:
                raise LargerError(f"{row['court']}: year-resampled interval missing")
            low = _rate(row["cluster_ci_low"], f"{row['court']}/cluster_ci_low")
            high = _rate(row["cluster_ci_high"], f"{row['court']}/cluster_ci_high")
            if not low <= rates["adjusted_rate"] <= high:
                raise LargerError(f"{row['court']}: adjusted rate outside its year-resampled interval")
            item.update(cluster_ci_low=low, cluster_ci_high=high)
        courts.append(item)
    if not courts:
        raise LargerError("no courts in the standardised result")
    courts.sort(key=lambda c: -c["adjusted_rate"])
    return courts


def _spread(std: dict) -> dict:
    return {k: float(std["spread"][k]) for k in ("point", "ci_low", "ci_high")}


def _cluster(std: dict):
    block = std.get("cluster")
    if not block:
        return None
    low, high = float(block["spread"]["ci_low"]), float(block["spread"]["ci_high"])
    if not 0 <= low <= high <= 1:
        raise LargerError("year-resampled spread interval is not ordered between 0 and 1")
    return {"ci_low": low, "ci_high": high, "min_clusters": int(min(block["n_clusters"].values()))}


def _selection(path) -> dict:
    """Court-level counts and rates from the selection check; the per-wording breakdown and sample counts are dropped."""
    doc = _load(path)
    try:
        courts = []
        for name, e in doc["courts"].items():
            rates = {k: _rate(e[k], f"{name}/{k}") for k in ("labelled_only_rate", "corrected_rate", "ci_low", "ci_high")}
            if not rates["ci_low"] <= rates["corrected_rate"] <= rates["ci_high"]:
                raise LargerError(f"{name}: corrected rate outside its interval")
            totals = e["totals"]
            courts.append({"name": str(name), "recorded": int(totals["granted"]) + int(totals["denied"]),
                           "unrecorded": int(totals["unrecorded"]), "n_sample": int(e["n_sample"]),
                           "decided_share": _rate(e["decided_share_of_unrecorded"], f"{name}/decided_share"), **rates})
        overall = doc["overall"]
        second = {"n": int(overall["second_reader_n"]), "agree": int(overall["second_reader_agree"])}
        indicative = bool(overall["indicative_only"])
    except (KeyError, TypeError, AttributeError) as exc:
        raise LargerError(f"selection result is missing a field or has the wrong shape ({exc!r})") from exc
    if not courts:
        raise LargerError("no courts in the selection result")
    if second["n"] < 0 or not 0 <= second["agree"] <= second["n"]:
        raise LargerError("second-reader counts are inconsistent")
    courts.sort(key=lambda c: -c["corrected_rate"])
    spread = {"labelled_only": max(c["labelled_only_rate"] for c in courts) - min(c["labelled_only_rate"] for c in courts),
              "corrected": max(c["corrected_rate"] for c in courts) - min(c["corrected_rate"] for c in courts)}
    return {"label": SELECTION_LABEL, "courts": courts, "spread": spread, "second_reader": second, "indicative_only": indicative}


def _gap_variants(path) -> dict:
    """Gap under each pre-fixed adjustment; only ids, wording, aggregate rates and counts are kept."""
    doc = _load(path)
    try:
        rows = []
        for v in doc["variants"]:
            gap = float(v["gap_points"])
            if not 0 <= gap <= 100:
                raise LargerError(f"variant {v['id']}: gap {gap!r} is not between 0 and 100 points")
            rates = {str(k): _rate(r, f"variant {v['id']}/{k}") for k, r in v["rates"].items()}
            rows.append({"id": str(v["id"]), "label": str(v["label"]), "gap_points": gap, "rates": rates,
                         "order": [str(c) for c in v["order"]], "highest": str(v["highest"]), "lowest": str(v["lowest"]),
                         "strata_used": None if v.get("strata_used") is None else int(v["strata_used"]),
                         "strata_total": None if v.get("strata_total") is None else int(v["strata_total"]),
                         "same_order_as_main": bool(v["same_order_as_main"])})
        main_gap = next(r["gap_points"] for r in rows if r["id"] == "1")
    except (KeyError, TypeError, AttributeError, StopIteration) as exc:
        raise LargerError(f"gap variants result is missing a field or has the wrong shape ({exc!r})") from exc
    if len(rows) < 2:
        raise LargerError("gap variants result has too few variants")
    gaps = [r["gap_points"] for r in rows]
    return {"label": GAP_LABEL, "variants": rows, "main_gap_points": main_gap,
            "range": {"low": min(gaps), "high": max(gaps)}}


def _reread(resections_path, main_path, after_path, strict_before_path, strict_after_path) -> dict:
    """Effect of the section-reader fix on the four courts: category coverage and the gap, before and after."""
    res = _load(resections_path)
    try:
        coverage = []
        for court, e in res["ruleB"].items():
            before, after = _rate(e["category_before"], f"{court}/before"), _rate(e["category_after"], f"{court}/after")
            coverage.append({"name": str(court), "before": before, "after": after, "gained": int(e["gained"])})
        gaps = {k: float(_load(p)["spread"]["point"]) * 100 for k, p in
                (("main_before", main_path), ("main_after", after_path),
                 ("strict_before", strict_before_path), ("strict_after", strict_after_path))}
    except (KeyError, TypeError, AttributeError) as exc:
        raise LargerError(f"section-reader rerun result is missing a field or has the wrong shape ({exc!r})") from exc
    if not coverage:
        raise LargerError("no courts in the section-reader rerun")
    coverage.sort(key=lambda c: c["before"] - c["after"])
    return {"label": REREAD_LABEL, "coverage": coverage, "gap": gaps, "line_points": 2.0}


STATUS_TABLE = "features_v2_validated4_parser2_status1_ruleB.parquet"
CANCELLATION_LIMITS = (
    "Each order's heading was checked for a bail-cancellation cue by a rule that no human has validated. The main figures leave out "
    "orders with a cancellation cue and orders whose heading could not be read.",
    "Other proceedings (modifying or extending interim bail, suspension of sentence, surrender, appeals) are not detected, so these "
    "are not verified merits-only bail orders.",
    "Orders whose heading could not be read are shown beside the main figures as a different population, not as an equivalent one. "
    "That reading is identical to the main one because none of those orders was eligible anyway; it says nothing about how often the rule "
    "misses a cancellation, which has not been measured.",
)


def _population(std: dict, paths: dict) -> dict:
    """Who is counted in the main comparison, and what the other readings of the cancellation question give (aggregate counts only)."""
    try:
        pop = std["population"]
        if pop["policy"] != SCREENED:
            raise LargerError(f"the main comparison is not under the {SCREENED} policy")
        earlier, unknown, status = _load(paths["earlier"]), _load(paths["unknown"]), _load(paths["status"])
        if unknown["population"]["policy"] != INCLUDES_UNKNOWN:
            raise LargerError(f"the sensitivity result is not under the {INCLUDES_UNKNOWN} policy")
        if earlier.get("population", {}).get("policy") not in (None, "legacy_assumed_false"):
            raise LargerError("the earlier-assumption result was not run under the earlier assumption")
        table = status["tables"][STATUS_TABLE]["populations"]
        by_court = {name: {"screened": int(table[SCREENED]["by_court"][name]), "includes_unknown": int(table[INCLUDES_UNKNOWN]["by_court"][name]),
                           "earlier": int(table["earlier_assumption_all_merits"]["by_court"][name])} for name in sorted(table[SCREENED]["by_court"])}
        sums = {k: sum(v[k] for v in by_court.values()) for k in ("screened", "includes_unknown", "earlier")}
        expected = {"screened": int(std["n_eligible"]), "includes_unknown": int(unknown["n_eligible"]), "earlier": int(earlier["n_eligible"])}
        if sums != expected:
            raise LargerError(f"population counts do not reconcile with the standardised results (counts {sums}, results {expected})")
        return {
            "policy": SCREENED, "description": POLICIES[SCREENED], "limits": list(CANCELLATION_LIMITS),
            "eligible": int(std["n_eligible"]), "excluded": {k: int(v) for k, v in pop["excluded"].items()},
            "unknown_in_frame": int(pop["unknown_status_in_frame"]),
            "readings": [
                {"key": "earlier", "label": "Earlier assumption: every order counted as a merits application (no status read)",
                 "n": expected["earlier"], "gap_points": float(earlier["spread"]["point"]) * 100},
                {"key": "screened", "label": "Main figures: no cancellation cue detected in the heading, and the heading was readable",
                 "n": expected["screened"], "gap_points": float(std["spread"]["point"]) * 100},
                {"key": "includes_unknown", "label": "Also counting orders whose heading could not be read (a different population)",
                 "n": expected["includes_unknown"], "gap_points": float(unknown["spread"]["point"]) * 100,
                 "unknown_admitted": int(unknown["population"]["unknown_status_admitted"])},
            ],
            "by_court": [{"name": n, **v} for n, v in by_court.items()],
        }
    except (KeyError, TypeError, AttributeError) as exc:
        raise LargerError(f"cancellation population inputs are missing a field or have the wrong shape ({exc!r})") from exc


def build_larger_view(standardized_path, ladder_path, sensitivity_path=None, wider_path=None, selection_path=None,
                      gap_variants_path=None, reread_paths=None, ladder_assessment_path=None, population_paths=None) -> dict:
    std, lad = _load(standardized_path), _load(ladder_path)
    courts = _courts(std, require_cluster=bool(std.get("cluster")))
    spread = _spread(std)
    sensitivity = None
    if sensitivity_path:
        other = _load(sensitivity_path)
        sensitivity = {"label": SENSITIVITY_LABEL, "courts": _courts(other, require_cluster=bool(other.get("cluster"))),
                       "spread": _spread(other), "cluster": _cluster(other),
                       "support": {"used": int(other["support"]["strata_used"]), "total": int(other["support"]["strata_total"])}}

    wider = None
    if wider_path:
        other = _load(wider_path)
        rows = _courts(other, require_cluster=bool(other.get("cluster")))
        shares = [c["labelled_share"] for c in rows if "labelled_share" in c]
        wider = {"label": WIDER_LABEL, "courts": rows, "spread": _spread(other), "cluster": _cluster(other),
                 "support": {"used": int(other["support"]["strata_used"]), "total": int(other["support"]["strata_total"])},
                 "n_eligible": int(other["n_eligible"]), "min_labelled_share": min(shares) if shares else None}

    models = []
    for key, label in MODELS:
        if key not in lad.get("models", {}) or any(m not in lad["models"][key] for m in METRICS):
            raise LargerError(f"ladder result missing model {key}")
        models.append({"key": key, "label": label, **{m: float(lad["models"][key][m]) for m in METRICS}})
    diff = lad["c_minus_b"]
    try:
        gates = _ladder_verdict(lad, ladder_path, ladder_assessment_path)
    except VerdictError as exc:
        raise LargerError(f"ladder validity assessment: {exc}") from exc
    return {
        "label": LABEL,
        "n_eligible": int(std["n_eligible"]),
        "courts": courts,
        "support": {"used": int(std["support"]["strata_used"]), "total": int(std["support"]["strata_total"])},
        "spread": spread,
        "cluster": _cluster(std),
        "sensitivity": sensitivity,
        "wider": wider,
        "selection": _selection(selection_path) if selection_path else None,
        "gap_variants": _gap_variants(gap_variants_path) if gap_variants_path else None,
        "reread": _reread(*reread_paths) if reread_paths else None,
        "population": _population(std, population_paths) if population_paths else None,
        "ladder": {
            "note": LADDER_NOTE,
            "n_test": int(lad["n"]["test"]), "test_grant_rate": float(lad["test_grant_rate"]), "models": models,
            "macro_f1_gain": {k: float(diff["macro_f1"][k]) for k in ("difference", "ci_low", "ci_high")},
            "brier_change": {k: float(diff["brier"][k]) for k in ("difference", "ci_low", "ci_high")},
            **gates,
        },
        "caveats": [str(c) for c in std.get("caveats", [])],
    }
