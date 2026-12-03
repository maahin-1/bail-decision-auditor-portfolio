"""Annotation schema, blinded review sheets, validation, scoring and adjudication (spec 2026-11-12; handoff P1-1).

Tooling only. Nothing here fills a label: a sheet leaves every reviewer field blank, a model reader must say it is a model
(reviewer_kind), and a sheet that is incomplete or not human-read blocks the claims that depend on it. The reviewer sheet holds
an opaque per-sheet item id, the order excerpt, and a pointer to the full document; the model label, rule flags, stratum and the
private order identity live in a separate key that the reviewer never sees. Original values are never overwritten: an
adjudication is a new row with its own provenance.
"""
import hashlib
import re

import pandas as pd

from ..dashboard.lookup import wilson_interval
from . import sampling as _sampling

REVIEWER_KINDS = ("human", "model")
PROVENANCE = ["reviewer_id", "reviewer_kind", "reviewed_on", "full_document_used"]
FIELDS = {
    "proceeding_type": ("bail_application_regular", "anticipatory_bail", "bail_cancellation", "bail_modification_or_extension",
                        "interim_bail_only", "suspension_of_sentence", "surrender_or_other", "not_a_bail_matter", "cannot_determine"),
    "bail_type": ("regular", "anticipatory", "unspecified", "cannot_determine"),
    "substantive_outcome": ("granted", "denied", "partly_granted", "withdrawn", "disposed_without_merits", "remanded_or_transferred",
                            "other", "cannot_determine"),
    "multiple_or_partial_result": ("no", "multiple_applicants", "partial_relief", "cannot_determine"),
    # an unclear legal result is a finding about the order; unreadable evidence is a finding about the file. Keep them apart.
    "result_clarity": ("clear", "unclear_legal_result", "unreadable_evidence"),
    "act_section_correct": ("yes", "no", "partly", "not_checked"),
    "custody_evidence": ("days_stated", "dates_stated", "stated_none", "not_stated", "cannot_determine"),
    "extraction_confidence": ("high", "medium", "low"),
}
FREE_TEXT = ("act_sections", "notes")
ABSTAIN = {"proceeding_type": "cannot_determine", "bail_type": "cannot_determine", "substantive_outcome": "cannot_determine",
           "multiple_or_partial_result": "cannot_determine", "custody_evidence": "cannot_determine"}
_ACT_LIST = re.compile(r"^(?:(?:IPC|BNS|NDPS|POCSO):[0-9]{1,3}[A-Z]{0,2}(?:\([A-Za-z0-9]{1,4}\))*)?(?:;(?:IPC|BNS|NDPS|POCSO):[0-9]{1,3}[A-Z]{0,2}(?:\([A-Za-z0-9]{1,4}\))*)*$")
SHEET_COLUMNS = ["item_id", "sample_id", "order_excerpt", "document_ref"] + list(FIELDS) + list(FREE_TEXT) + PROVENANCE
KEY_COLUMNS = ["item_id", "order_uid", "stratum", "is_reserve", "plan_sha256", "sample_id", "excerpt_state"]

# Ontology adapter (Phase 1, item 3). The reviewer's proceeding_type has nine values; the rule being measured says true, false or
# unknown about ONE of them (cancellation). They are different label spaces, so they are never compared raw: a versioned mapping says
# which proceeding types are a cancellation, which are outside the approved target, and which cannot be decided. This mapping is
# proposed by the project and is NOT approved by a legal or domain reviewer; scoring prints that status with every result.
PROPOSED_ONTOLOGY_V1 = {
    "id": "proceeding_ontology_v1",
    "status": "proposed by the project; not approved by a legal or domain reviewer",
    "cancellation": ["bail_cancellation"],
    "not_cancellation": ["bail_application_regular", "anticipatory_bail", "bail_modification_or_extension", "interim_bail_only",
                         "suspension_of_sentence", "surrender_or_other", "not_a_bail_matter"],
    "in_scope": ["bail_application_regular", "anticipatory_bail"],
    "out_of_scope": ["bail_cancellation", "bail_modification_or_extension", "interim_bail_only", "suspension_of_sentence", "surrender_or_other",
                     "not_a_bail_matter"],
    "undetermined": ["cannot_determine"],
}
ONTOLOGIES = {"proposed_v1": PROPOSED_ONTOLOGY_V1}
SCREEN_STATES = ("true", "false", "unknown")


class AnnotationError(Exception):
    """A sheet is malformed, or a tool was asked to do something that would mislabel who read an order."""


def make_sheet(sample: pd.DataFrame, plan_sha256: str, sample_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(reviewer sheet, private key). `sample` has order_uid, stratum, is_reserve, order_excerpt and document_ref (and optionally
    excerpt_state); no model label may be in it. Item ids carry the draw's id, so an item id from another sample can never match, and the
    order of items is a function of the sample id and the orders, not of the row order of `sample`."""
    leaks = [c for c in sample.columns if c.startswith(("model_", "rule_", "mapped", "outcome", "label"))]
    if leaks:
        raise AnnotationError(f"the sample carries columns a blinded reviewer must not see: {leaks}")
    if not re.fullmatch(r"[0-9a-f]{64}", str(sample_id)):
        raise AnnotationError("sample_id must be the draw's SHA-256 (sampling.draw report)")
    if sample["order_uid"].duplicated().any():
        raise AnnotationError("the sample has a repeated order_uid")
    order = sorted(sample.index, key=lambda i: hashlib.sha256(f"{sample_id}|{sample.at[i, 'order_uid']}".encode("utf-8")).hexdigest())
    shuffled = sample.loc[order].reset_index(drop=True)
    ids = [f"item-{sample_id[:8]}-{i + 1:04d}" for i in range(len(shuffled))]
    sheet = pd.DataFrame({"item_id": ids, "sample_id": sample_id, "order_excerpt": shuffled["order_excerpt"], "document_ref": shuffled["document_ref"]})
    for column in list(FIELDS) + list(FREE_TEXT) + PROVENANCE:
        sheet[column] = ""
    states = shuffled["excerpt_state"] if "excerpt_state" in shuffled.columns else pd.Series("ok", index=shuffled.index)
    key = pd.DataFrame({"item_id": ids, "order_uid": shuffled["order_uid"], "stratum": shuffled["stratum"],
                        "is_reserve": shuffled["is_reserve"], "plan_sha256": plan_sha256, "sample_id": sample_id, "excerpt_state": states})
    return sheet[SHEET_COLUMNS], key[KEY_COLUMNS]


def validate_sheet(sheet: pd.DataFrame, *, require_human: bool = False, require_complete: bool = False) -> list[str]:
    """Problems with a reviewer sheet (empty = acceptable). A blank field is incomplete, not wrong; an unknown value is wrong."""
    problems = []
    missing = [c for c in SHEET_COLUMNS if c not in sheet.columns]
    if missing:
        return [f"missing columns: {missing}"]
    if sheet["item_id"].duplicated().any():
        problems.append("item_id is not unique")
    if sheet["sample_id"].astype(str).str.strip().nunique() != 1 or (sheet["sample_id"].astype(str).str.strip() == "").any():
        problems.append("a sheet must carry exactly one non-empty sample_id")
    for field, allowed in FIELDS.items():
        values = sheet[field].astype(str).str.strip()
        bad = sorted(set(values) - set(allowed) - {""})
        if bad:
            problems.append(f"{field}: unrecognised values {bad}")
    bad_sections = [v for v in sheet["act_sections"].astype(str).str.strip() if not _ACT_LIST.match(v)]
    if bad_sections:
        problems.append(f"act_sections: {len(bad_sections)} entries are not a list like IPC:302;NDPS:20(b)")
    filled = sheet[list(FIELDS)].astype(str).apply(lambda col: col.str.strip() != "").any(axis=1)
    kinds = sheet["reviewer_kind"].astype(str).str.strip()
    if sorted(set(kinds[filled]) - set(REVIEWER_KINDS)):
        problems.append("a labelled row has no reviewer_kind of human or model")
    for column in ("reviewer_id", "reviewed_on", "full_document_used"):
        if (sheet.loc[filled, column].astype(str).str.strip() == "").any():
            problems.append(f"a labelled row has no {column}")
    if sorted(set(sheet.loc[filled, "full_document_used"].astype(str).str.strip()) - {"yes", "no", ""}):
        problems.append("full_document_used must be yes or no")
    if require_human and (kinds[filled] != "human").any():
        problems.append("a model-read row is in a sheet that must be human-read; model labels are never counted as human")
    if require_complete:
        blank = int((~sheet[list(FIELDS)].astype(str).apply(lambda col: col.str.strip() != "").all(axis=1)).sum())
        if blank:
            problems.append(f"{blank} rows are incomplete")
    return problems


def _unique(frame: pd.DataFrame, column: str, what: str) -> None:
    if frame[column].duplicated().any():
        raise AnnotationError(f"{what} has repeated {column} values; a join would multiply observations")


def _truthy(value) -> bool:
    return str(value).strip().lower() == "true"


def verify_lineage(sheet: pd.DataFrame, key: pd.DataFrame, ledger: dict, *, report: dict) -> dict:
    """Refuse any consumer of a sheet unless sheet, key, ledger and report belong to one draw, and return the ledger state DERIVED from
    the ledger's item records and the draw. Item ids are opaque and reused across samples, so the sample id (the draw's hash over plan,
    frame binding, selection and strata) is what ties them. The ledger is validated against the report (roles, replacement links,
    active set and every cached count re-derived, see `sampling.validate_ledger`); its cached `active` and `counts` are never trusted.
    The key must list exactly the sheet's items and exactly the ledger's drawn orders, with the stratum and reserve flag the ledger has."""
    if report is None:
        raise AnnotationError("the draw's report is required: a ledger is validated against the draw it came from")
    sample_ids = {str(v).strip() for v in sheet["sample_id"]} | {str(v).strip() for v in key["sample_id"]} | {ledger.get("sample_id"), report.get("sample_id")}
    if len(sample_ids) != 1:
        raise AnnotationError("the sheet, key, ledger and report come from different samples (sample_id differs); item ids from another draw never join")
    plans = {str(v).strip() for v in key["plan_sha256"]} | {ledger.get("plan_sha256"), report.get("plan_sha256")}
    if len(plans) != 1:
        raise AnnotationError("the key, ledger and report name different plans")
    try:
        state = _sampling.validate_ledger(ledger, report)
    except _sampling.PlanError as error:
        raise AnnotationError(f"the ledger does not reconcile with the draw: {error}") from error
    _unique(sheet, "item_id", "the sheet")
    _unique(key, "item_id", "the key")
    _unique(key, "order_uid", "the key")
    if set(sheet["item_id"]) != set(key["item_id"]):
        extra, lost = sorted(set(sheet["item_id"]) - set(key["item_id"])), sorted(set(key["item_id"]) - set(sheet["item_id"]))
        raise AnnotationError(f"the sheet and key do not list the same items (sheet only: {extra[:3]}, key only: {lost[:3]})")
    drawn = {r["order_uid"]: r for r in state["items"]}
    if set(key["order_uid"]) != set(drawn):
        raise AnnotationError("the key and the ledger do not cover the same drawn orders")
    for row in key.itertuples():
        item = drawn[row.order_uid]
        if str(row.stratum) != item["stratum"] or _truthy(row.is_reserve) != item["role"].startswith("reserve"):
            raise AnnotationError(f"the key's stratum or reserve flag for {row.order_uid} differs from the ledger's")
    return state


def _items(sheet: pd.DataFrame, key: pd.DataFrame, ledger: dict, report: dict) -> tuple[pd.DataFrame, dict]:
    """Every item of a sheet joined one to one to its key row, with `active` from the DERIVED ledger state (never a cached copy)."""
    state = verify_lineage(sheet, key, ledger, report=report)
    merged = sheet.merge(key[["item_id", "order_uid", "stratum", "is_reserve"]], on="item_id", how="inner", validate="one_to_one")
    merged["active"] = merged["order_uid"].isin(state["active"])
    return merged, state


def _labelled(frame: pd.DataFrame) -> pd.Series:
    return frame[list(FIELDS)].astype(str).apply(lambda col: col.str.strip() != "").any(axis=1)


def effective_rows(sheet: pd.DataFrame, key: pd.DataFrame, ledger: dict, *, report: dict) -> tuple[pd.DataFrame, dict]:
    """(HUMAN-labelled rows of the effective sample, accounting). Only items the validated ledger lists as active are scored: usable
    primaries and reserves activated for an unusable primary. A reserve someone happened to label, a primary the ledger calls unusable,
    a duplicate, and any model-read row are excluded and counted, never scored. Joins are validated one to one, and the accounting
    counts come from the derived ledger state."""
    merged, state = _items(sheet, key, ledger, report)
    is_active = merged["active"]
    labelled = _labelled(merged)
    human = merged["reviewer_kind"].astype(str).str.strip() == "human"
    rows = merged[is_active & labelled & human].copy()
    accounting = {
        "sample_id": report["sample_id"], "active_in_ledger": len(state["active"]), "active_reviewed_by_human": int(len(rows)),
        "active_not_yet_reviewed": int((is_active & ~labelled).sum()),
        "labelled_but_inactive_excluded": int((~is_active & labelled).sum()),
        "model_read_active_excluded": int((is_active & labelled & ~human).sum()),
        "ledger_counts": state["counts"], "unreplaced_primaries": len(state["unreplaced_primaries"])}
    return rows, accounting


def agreement(a: pd.DataFrame, b: pd.DataFrame, field: str, *, key: pd.DataFrame, ledger: dict, report: dict, human_only: bool = False) -> dict:
    """Agreement of two readers on one field over the ACTIVE items both labelled. Both sheets must come from this draw (one sample
    id, unique item ids, one-to-one joins to the key, ledger validated against the report); a duplicated reader row, a sheet from
    another generation or a corrupted ledger is refused, and an item the ledger does not list as active (an unused reserve, an
    unusable primary) is excluded and counted. Abstentions count as their own value. Counts and the proportion are descriptive;
    there is no pooled interval, because the items are a stratified sample with unequal inclusion probabilities."""
    first, _ = _items(a, key, ledger, report)
    second, _ = _items(b, key, ledger, report)
    if human_only:
        first = first[first["reviewer_kind"].astype(str).str.strip() == "human"]
        second = second[second["reviewer_kind"].astype(str).str.strip() == "human"]
    merged = first[["item_id", "stratum", "active", field]].merge(second[["item_id", field]], on="item_id", suffixes=("_a", "_b"), validate="one_to_one")
    both = (merged[f"{field}_a"].astype(str).str.strip() != "") & (merged[f"{field}_b"].astype(str).str.strip() != "")
    used = merged[both & merged["active"]]
    n = int(len(used))
    same = used[f"{field}_a"] == used[f"{field}_b"]
    out = {"n": n, "agree": int(same.sum()), "disagree": n - int(same.sum()), "items_disagreeing": sorted(used.loc[~same, "item_id"]),
           "inactive_items_excluded": int((both & ~merged["active"]).sum()),
           "per_stratum": {str(s): {"n": int(len(g)), "agree": int((g[f"{field}_a"] == g[f"{field}_b"]).sum())} for s, g in used.groupby("stratum")},
           "design_note": "descriptive counts of active items; no pooled interval"}
    if n:
        out["agreement"] = out["agree"] / n
    return out


def _filled(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip() != ""


def _require_bound(reference: pd.Series, report: dict, what: str) -> None:
    """A scoring reference must come from `sampling.bound_series`, which re-verifies the frame against the draw at scoring time."""
    meta = getattr(reference, "attrs", {}) or {}
    if meta.get("bound_to_sample_id") != report["sample_id"] or meta.get("frame_content_sha256") != report["frame"]["content_sha256"]:
        raise AnnotationError(f"the {what} is not bound to this sample's frame: build it with sampling.bound_series(frame, report, column), "
                              "which re-verifies the frame content against the draw")


def _class_counts(part: pd.DataFrame, field: str, label: str) -> tuple[int, int, int]:
    human = part[field] == label
    ref = part["reference"] == label
    return int(human.sum()), int(ref.sum()), int((human & ref).sum())


def score_against(sheet: pd.DataFrame, key: pd.DataFrame, reference: pd.Series, field: str, *, ledger: dict, report: dict) -> dict:
    """Confusion matrix and per-class counts of a reference label indexed by order_uid against HUMAN review, for a reference in the SAME
    label space as `field` (for example a rule's bail type against a reviewer's bail type). A reference whose values are not values of
    the field (the cancellation screen's true/false/unknown against proceeding_type) is refused: use `score_cancellation_screen` with
    an explicit ontology. The reference must be bound to the draw's frame (`sampling.bound_series`). Only the validated ledger's active
    items are scored; abstentions are reported.

    The pooled figures are descriptive counts and unweighted sample proportions of a stratified sample with unequal inclusion
    probabilities: they carry no interval and are not population estimates. Intervals are given per stratum only, where the
    sample within a stratum is a simple random sample; no weighted estimator exists."""
    if field not in FIELDS:
        raise AnnotationError(f"unknown field {field}")
    _require_bound(reference, report, "reference")
    if not reference.index.is_unique:
        raise AnnotationError("the reference has repeated order_uid values; a join would multiply observations")
    space = {str(v) for v in reference.dropna().unique()}
    bad = sorted(space - set(FIELDS[field]))
    if bad:
        raise AnnotationError(f"the reference labels {bad} are not values of {field}: incompatible label spaces. Use an explicit versioned "
                              "ontology adapter (score_cancellation_screen) instead of comparing them raw")
    rows, accounting = effective_rows(sheet, key, ledger, report=report)
    merged = rows[_filled(rows[field])].copy()
    missing = [u for u in merged["order_uid"] if u not in reference.index]
    if missing:
        raise AnnotationError(f"{len(missing)} reviewed orders have no reference label")
    merged["reference"] = merged["order_uid"].map(reference).astype(str)
    abstain = ABSTAIN.get(field)
    abstained = merged[field] == abstain if abstain else pd.Series(False, index=merged.index)
    scored = merged[~abstained]
    labels = sorted(set(scored[field]) | set(scored["reference"]))
    matrix = pd.crosstab(scored[field], scored["reference"]).reindex(index=labels, columns=labels, fill_value=0)
    classes = {}
    for label in labels:
        human_n, ref_n, tp = _class_counts(scored, field, label)
        entry = {"human_n": human_n, "reference_n": ref_n, "true_positive": tp}
        if human_n:
            entry["sample_sensitivity"] = tp / human_n
        if ref_n:
            entry["sample_precision"] = tp / ref_n
        classes[label] = entry
    per_stratum = {}
    for stratum, part in scored.groupby("stratum"):
        entries = {}
        for label in sorted(set(part[field]) | set(part["reference"])):
            human_n, ref_n, tp = _class_counts(part, field, label)
            entry = {"human_n": human_n, "reference_n": ref_n, "true_positive": tp}
            if human_n:
                entry["sensitivity"], (entry["sens_low"], entry["sens_high"]) = tp / human_n, wilson_interval(tp, human_n)
            if ref_n:
                entry["precision"], (entry["prec_low"], entry["prec_high"]) = tp / ref_n, wilson_interval(tp, ref_n)
            entries[label] = entry
        per_stratum[str(stratum)] = {"n_scored": int(len(part)), "classes": entries,
                                     "interval_scope": "Wilson intervals valid within this one stratum only; never combine them across strata"}
    return {"field": field, "n_scored": int(len(scored)), "n_abstained": int(abstained.sum()), "n_model_rows_excluded": accounting["model_read_active_excluded"],
            "accounting": accounting,
            "confusion": {r: {c: int(matrix.loc[r, c]) for c in labels} for r in labels}, "classes": classes, "per_stratum": per_stratum,
            "coverage_by_stratum": {str(k): int(v) for k, v in scored["stratum"].value_counts().items()},
            "design_note": "pooled figures are descriptive counts and unweighted sample proportions, with no pooled interval and no population "
                           "estimate; intervals appear per stratum only; no weighted estimator exists until a reviewer-approved design"}


def validate_ontology(ontology: dict) -> None:
    """The mapping must place every proceeding_type value exactly once in the cancellation question and exactly once in the scope question."""
    values = set(FIELDS["proceeding_type"])
    for question, classes in (("cancellation", ("cancellation", "not_cancellation", "undetermined")), ("scope", ("in_scope", "out_of_scope", "undetermined"))):
        seen = [v for c in classes for v in ontology.get(c, [])]
        if sorted(seen) != sorted(values):
            raise AnnotationError(f"the ontology does not map every proceeding_type value exactly once for the {question} question "
                                  f"(missing {sorted(values - set(seen))}, repeated or unknown {sorted(set(v for v in seen if seen.count(v) > 1) | (set(seen) - values))})")
    if not ontology.get("id") or not ontology.get("status"):
        raise AnnotationError("an ontology needs an id and a status that says who approved it")


def _wilson_row(k: int, n: int) -> dict:
    return {"k": k, "n": n} if not n else {"k": k, "n": n, "rate": k / n, "low": wilson_interval(k, n)[0], "high": wilson_interval(k, n)[1]}


def score_cancellation_screen(sheet: pd.DataFrame, key: pd.DataFrame, screen: pd.Series, *, ledger: dict, ontology: dict, report: dict) -> dict:
    """The cancellation screen (true / false / unknown by order_uid) against HUMAN proceeding_type, through an explicit ontology.
    Four quantities are kept apart, each from the active human-read items only:
      1. cancellation misses: among orders the screen RETAINED (false), those a human calls a cancellation;
      2. out-of-scope proceedings among retained orders (any proceeding outside the approved target, which includes cancellations; the
         part that is not a cancellation is reported on its own);
      3. cancellation sensitivity: of the human-confirmed cancellations in the sample, how many the screen flagged (undefined, not 100%,
         when the sample holds none);
      4. screen precision: of the orders the screen flagged, how many a human calls a cancellation.
    Unknown screen states and undetermined or multiple/partial human states are preserved and reported, never folded into a binary.
    The figures are counts of a stratified sample with unequal inclusion probabilities. Per-stratum intervals are valid within a
    stratum; the pooled figures are descriptive counts, carry no pooled interval and are NOT population estimates (no weighted
    estimator has been built; its design awaits the reviewers)."""
    validate_ontology(ontology)
    _require_bound(screen, report, "screen")
    if not screen.index.is_unique:
        raise AnnotationError("the screen has repeated order_uid values; a join would multiply observations")
    space = {str(v) for v in screen.dropna().unique()}
    if not space <= set(SCREEN_STATES):
        raise AnnotationError(f"the screen's values {sorted(space - set(SCREEN_STATES))} are not true, false or unknown")
    rows, accounting = effective_rows(sheet, key, ledger, report=report)
    rows = rows[_filled(rows["proceeding_type"])].copy()
    missing = [u for u in rows["order_uid"] if u not in screen.index]
    if missing:
        raise AnnotationError(f"{len(missing)} reviewed orders have no screen value")
    rows["screen"] = rows["order_uid"].map(screen).astype(str)
    cancel = {**dict.fromkeys(ontology["cancellation"], "cancellation"), **dict.fromkeys(ontology["not_cancellation"], "not_cancellation")}
    rows["cancel_state"] = rows["proceeding_type"].map(lambda v: cancel.get(v, "undetermined"))
    scope = {**dict.fromkeys(ontology["in_scope"], "in_scope"), **dict.fromkeys(ontology["out_of_scope"], "out_of_scope")}
    rows["scope_state"] = rows["proceeding_type"].map(lambda v: scope.get(v, "undetermined"))
    mixed = rows["multiple_or_partial_result"].astype(str).str.strip().isin(["multiple_applicants", "partial_relief", "cannot_determine"])
    by_screen = {}
    for state in SCREEN_STATES:
        part = rows[rows["screen"] == state]
        by_screen[state] = {"reviewed": int(len(part)), "cancellation_state": {k: int(v) for k, v in part["cancel_state"].value_counts().items()},
                            "scope_state": {k: int(v) for k, v in part["scope_state"].value_counts().items()},
                            "proceeding_type": {k: int(v) for k, v in part["proceeding_type"].value_counts().items()}}
    kept = rows[rows["screen"] == "false"]
    determinable_c = kept[kept["cancel_state"] != "undetermined"]
    determinable_s = kept[kept["scope_state"] != "undetermined"]
    misses = int((determinable_c["cancel_state"] == "cancellation").sum())
    out_of_scope = int((determinable_s["scope_state"] == "out_of_scope").sum())
    out_not_cancel = int(((determinable_s["scope_state"] == "out_of_scope") & (determinable_s["cancel_state"] != "cancellation")).sum())
    per_stratum = {}
    for stratum, part in kept.groupby("stratum"):
        d = part[part["cancel_state"] != "undetermined"]
        o = part[part["scope_state"] != "undetermined"]
        per_stratum[str(stratum)] = {"cancellation_misses": _wilson_row(int((d["cancel_state"] == "cancellation").sum()), int(len(d))),
                                     "out_of_scope_retained": _wilson_row(int((o["scope_state"] == "out_of_scope").sum()), int(len(o)))}
    confirmed = rows[rows["cancel_state"] == "cancellation"]
    caught = int((confirmed["screen"] == "true").sum())
    sensitivity = {"human_confirmed_cancellations": int(len(confirmed)), "screen_true": caught,
                   "screen_false": int((confirmed["screen"] == "false").sum()), "screen_unknown": int((confirmed["screen"] == "unknown").sum())}
    if len(confirmed):
        sensitivity["sensitivity_unweighted_sample_proportion"] = caught / len(confirmed)
    else:
        sensitivity["sensitivity_unweighted_sample_proportion"] = None
        sensitivity["undefined_reason"] = "no human-confirmed cancellation in the active sample: sensitivity is undefined, not 100%"
    flagged = rows[rows["screen"] == "true"]
    flagged_d = flagged[flagged["cancel_state"] != "undetermined"]
    return {
        "ontology": {"id": ontology["id"], "status": ontology["status"]}, "accounting": accounting, "by_screen_state": by_screen,
        "cancellation_misses_among_retained": {"misses": misses, "determinable": int(len(determinable_c)),
                                               "undetermined": int(len(kept) - len(determinable_c)), "retained_reviewed": int(len(kept))},
        "out_of_scope_among_retained": {"out_of_scope": out_of_scope, "of_which_not_cancellation": out_not_cancel,
                                        "determinable": int(len(determinable_s)), "undetermined": int(len(kept) - len(determinable_s))},
        "cancellation_sensitivity": sensitivity,
        "screen_precision": {"flagged_reviewed": int(len(flagged)), "human_cancellation": int((flagged_d["cancel_state"] == "cancellation").sum()),
                             "determinable": int(len(flagged_d))},
        "per_stratum_retained": per_stratum,
        "multiple_or_partial_or_undetermined_result_preserved": int(mixed.sum()),
        "design_note": "descriptive counts of a stratified sample with unequal inclusion probabilities; per-stratum intervals only; "
                      "not population estimates; no weighted estimator exists until a reviewer-approved design",
        "human_rows_only": True,
    }


def ai_diagnostic(sheet: pd.DataFrame, key: pd.DataFrame, ledger: dict, *, other: pd.DataFrame | None = None, report: dict) -> dict:
    """Counts and agreement for an AI-read sheet, for debugging only. It can never satisfy a human gate and makes no accuracy claim:
    the result says so, and no label from it is treated as human anywhere in this module. It reads the same validated effective
    sample as the human scorer: the ledger is re-derived from the draw, only active items are counted, and agreement with a second
    reader is computed over active items of one generation."""
    merged, _ = _items(sheet, key, ledger, report)
    active = merged[merged["active"]]
    labelled = active[_labelled(active)]
    out = {"mode": "ai_diagnostic", "human_gate_satisfied": False, "population_claim": None,
           "note": "AI readings are debugging evidence. They never count as human review and carry no accuracy or population claim.",
           "active_items": int(len(active)), "labelled_active_items": int(len(labelled)),
           "reviewer_kinds": {k: int(v) for k, v in labelled["reviewer_kind"].astype(str).value_counts().items()},
           "proceeding_type_counts": {k: int(v) for k, v in labelled["proceeding_type"].value_counts().items()}}
    if other is not None:
        out["agreement_with_second_reader"] = {f: {k: v for k, v in agreement(sheet, other, f, key=key, ledger=ledger, report=report).items()
                                                   if k not in ("items_disagreeing", "per_stratum")} for f in FIELDS}
    return out


def disagreements(a: pd.DataFrame, b: pd.DataFrame, *, key: pd.DataFrame, ledger: dict, report: dict) -> pd.DataFrame:
    """One row per ACTIVE item and field where two human reviewers differ (both non-blank): the queue for adjudication. It goes through
    the same validation as scoring, so a duplicated reader row, a sheet from another generation, a corrupted ledger, or an item the
    ledger does not list as active can neither enter nor hide a dispute."""
    rows = []
    for field in FIELDS:
        info = agreement(a, b, field, key=key, ledger=ledger, report=report, human_only=True)
        rows += [{"item_id": i, "field": field} for i in info["items_disagreeing"]]
    return pd.DataFrame(rows, columns=["item_id", "field"])


def adjudicate(queue: pd.DataFrame, decisions: pd.DataFrame) -> pd.DataFrame:
    """Final rows for disputed (item, field) pairs. `decisions` needs item_id, field, value, adjudicator_id, adjudicated_on, basis.
    Every queued pair needs a decision with all provenance; a decision for something not queued is refused."""
    need = ["item_id", "field", "value", "adjudicator_id", "adjudicated_on", "basis"]
    missing = [c for c in need if c not in decisions.columns]
    if missing:
        raise AnnotationError(f"decisions missing columns: {missing}")
    for column in need:
        if (decisions[column].astype(str).str.strip() == "").any():
            raise AnnotationError(f"a decision has an empty {column}")
    bad = [r.field for r in decisions.itertuples() if r.value not in FIELDS.get(r.field, ())]
    if bad:
        raise AnnotationError(f"decision values outside the allowed set for fields {sorted(set(bad))}")
    queued = set(zip(queue["item_id"], queue["field"]))
    decided = set(zip(decisions["item_id"], decisions["field"]))
    if decided - queued:
        raise AnnotationError("a decision was given for an item and field that was not in dispute")
    if queued - decided:
        raise AnnotationError(f"{len(queued - decided)} disputed items still have no adjudication")
    return decisions[need].copy()
