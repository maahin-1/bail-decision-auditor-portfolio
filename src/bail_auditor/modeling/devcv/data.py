"""Admit rows under the target policy and build the model frame with stable group ids (protocol sections `dataset` and `grouping`).

Admission goes through the validated frame (ingestion.target_status.validated_rows), which refuses a table whose usable rows lack
provenance and leaves quarantined rows out. This phase then keeps only what the protocol names (source-annotated Bail1200). The counts
are read from the table and recorded; none is hard-coded here.
"""
import hashlib
import re

import pandas as pd

from ..prepare import OUTCOME_PHRASE_PATTERN, REQUIRED_COLUMNS, build_model_frame, grouping_key, mask_outcome_phrases
from ...ingestion.target_status import QuarantineError, validated_rows
from .protocol import canonical_sha256

META_COLUMNS = ["court", "decision_year", "bail_type", "bail_cancellation_case", "crime_type", "region"]
# Words that state or imply how a bail application was decided. A coarse count of how many masked summaries still carry one; it is
# not a measure of leakage and not a claim that the rest of the text is free of outcome cues.
DECISION_WORDS = re.compile(r"\b(?:grant(?:ed|ing|s)?|allow(?:ed|ing|s)?|den(?:ied|ying|ies)|reject(?:ed|ing|s)?|refus(?:ed|ing|es)|"
                            r"dismiss(?:ed|ing|es)|acquit(?:ted|tal)?|convict(?:ed|ion)?)\b", re.IGNORECASE)


class AdmissionError(ValueError):
    """Nothing could be admitted, or the admitted rows contradict the protocol."""


def stable_group_id(key: str) -> str:
    return "g" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _normalize(text) -> str:
    return re.sub(r"\s+", " ", "" if pd.isna(text) else str(text)).strip()


def frame_sha256(frame: pd.DataFrame) -> str:
    rows = sorted([str(r.case_id), str(r.group_id), int(r.label), str(r.text)] for r in frame.itertuples(index=False))
    return canonical_sha256(rows)


def preprocessing_sha256(protocol: dict) -> str:
    return canonical_sha256({"mask_pattern": OUTCOME_PHRASE_PATTERN.pattern, "mask_flags": int(OUTCOME_PHRASE_PATTERN.flags),
                             "grouping_key": "whitespace collapsed, lower-cased", "group_id": protocol["grouping"]["group_id"],
                             "protocol_preprocessing": protocol["preprocessing"]})


def admit_frame(table: pd.DataFrame, protocol: dict):
    """Return (frame, meta, manifest). `frame` has case_id, source_dataset, text, label (1 = bail_granted), group_id, group_key_sha256,
    sorted by (group_id, case_id). `meta` holds descriptive columns for error analysis; models never see them."""
    needed = REQUIRED_COLUMNS + ["bail_target", "bail_target_status"]
    absent = [c for c in needed if c not in table.columns]
    if absent:
        raise QuarantineError(f"the table lacks {absent}; the target-status table is required")
    kept, status_report = validated_rows(table)
    admitted_rule = protocol["dataset"]["admitted"]
    in_scope = kept["bail_target_status"].isin(admitted_rule["bail_target_status"]) & kept["source_dataset"].isin(admitted_rule["source_dataset"])
    out_of_scope = kept[~in_scope]
    admitted_table = kept[in_scope].reset_index(drop=True)
    if admitted_table.empty:
        raise AdmissionError("no row satisfies the protocol's admission rule")

    frame = build_model_frame(admitted_table, mode="validated")
    # the frame's own policy describes only the already-filtered table; record the whole table's counts and this phase's scope
    policy = {**status_report, "mode": "validated", "phase_admission": admitted_rule, "usable_but_out_of_phase_scope": int(len(out_of_scope))}
    keys = frame["text"].map(grouping_key)
    full = keys.map(lambda k: hashlib.sha256(k.encode("utf-8")).hexdigest())
    ids = keys.map(stable_group_id)
    if full.nunique() != ids.nunique():
        raise AdmissionError("two different group keys share the same 16-digit group id; lengthen the id")
    frame = frame.assign(group_id=ids.to_numpy(), group_key_sha256=full.to_numpy())
    frame = frame.sort_values(["group_id", "case_id"], kind="mergesort").reset_index(drop=True)
    frame.attrs["target_policy"] = policy

    meta_cols = [c for c in META_COLUMNS if c in admitted_table.columns]
    meta = admitted_table.set_index("case_id")[meta_cols].reindex(frame["case_id"]).reset_index()

    # group structure, conflicts, masking
    by_group = frame.groupby("group_id")
    sizes = by_group.size()
    duplicates = [{"group_id": gid, "n": int(sizes[gid]), "case_ids": sorted(g["case_id"]), "labels": sorted(set(int(v) for v in g["label"]))}
                  for gid, g in by_group if len(g) > 1]
    conflicts = [d for d in duplicates if len(d["labels"]) > 1]
    original = admitted_table["fact_summary"].map(_normalize)
    masked = admitted_table["fact_summary"].map(mask_outcome_phrases)
    lengths = frame["text"].str.len()
    manifest = {
        "target_policy": policy,
        "target_status_report": status_report,
        "rows_in_table": int(len(table)),
        "rows_usable_as_validated_target": int(status_report["kept"]),
        "rows_excluded_as_not_usable": int(status_report["excluded"]),
        "excluded_by_status": {k: v for k, v in status_report["by_status"].items() if k not in {"source_annotated", "adjudicated"}},
        "rows_usable_but_out_of_phase_scope": int(len(out_of_scope)),
        "out_of_phase_scope_by_status_and_source": {f"{s}|{d}": int(n) for (s, d), n in
                                                    out_of_scope.groupby(["bail_target_status", "source_dataset"]).size().items()},
        "rows_admitted": int(len(frame)),
        "admitted_by_status": {k: int(v) for k, v in admitted_table["bail_target_status"].value_counts().items()},
        "admitted_by_source": {k: int(v) for k, v in admitted_table["source_dataset"].value_counts().items()},
        "label_counts": {"bail_denied(0)": int((frame["label"] == 0).sum()), "bail_granted(1)": int((frame["label"] == 1).sum())},
        "groups": {"n_groups": int(sizes.size), "n_groups_with_repeated_input": len(duplicates),
                   "rows_in_repeated_groups": int(sum(d["n"] for d in duplicates)),
                   "repeated_groups": duplicates[:50], "repeated_groups_truncated": len(duplicates) > 50,
                   "conflicting_label_groups": conflicts, "n_conflicting_label_groups": len(conflicts),
                   "conflict_handling": "kept whole in one fold; labels not altered"},
        "text": {"chars_min": int(lengths.min()), "chars_median": float(lengths.median()), "chars_max": int(lengths.max()),
                 "empty_after_masking": int((lengths == 0).sum())},
        "masking": {"rows_changed_by_masking": int((original != masked).sum()),
                    "rows_still_containing_a_decision_word": int(frame["text"].str.contains(DECISION_WORDS).sum()),
                    "note": "masking removes known outcome wording; a decision word can remain in other phrasing. This count is "
                            "descriptive, not a measure of leakage, and masking does not make the input facts-only"},
        "frame_sha256": frame_sha256(frame),
        "preprocessing_sha256": preprocessing_sha256(protocol),
    }
    return frame, meta, manifest
