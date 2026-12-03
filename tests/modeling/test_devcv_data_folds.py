"""Development benchmark: target policy / quarantine, stable groups, and grouped folds. Synthetic fixtures only; no result here is research."""
import hashlib
from pathlib import Path

import pandas as pd
import pytest

from bail_auditor.ingestion.target_status import (CONTRACT, QUARANTINED, QuarantineError, adjudication_digest, apply_adjudications,
                                                  provisional_ai_reviews)
from bail_auditor.modeling.devcv.data import AdmissionError, admit_frame, stable_group_id
from bail_auditor.modeling.devcv.folds import FoldError, check_folds, folds_sha256, make_folds
from bail_auditor.modeling.devcv.protocol import load_protocol
from frames import build_target_status_table

PROTOCOL = load_protocol(Path(__file__).resolve().parents[2] / "experiments" / "dev_cv_bail1200_v1" / "protocol.json")


def admitted(**kwargs):
    return admit_frame(build_target_status_table(**kwargs), PROTOCOL)


# ---- quarantine enforcement and target policy ----------------------------------------------------------------------------------

def test_quarantined_rows_never_enter_and_the_counts_are_recorded_not_assumed():
    frame, meta, manifest = admitted(n_bail=60, n_ildc=9)
    assert set(frame["source_dataset"]) == {"bail1200"}
    assert not frame["case_id"].str.startswith("ildc").any()
    assert manifest["rows_in_table"] == 60 + 2 + 9 and manifest["rows_admitted"] == 62
    assert manifest["excluded_by_status"] == {QUARANTINED: 9} and manifest["rows_excluded_as_not_usable"] == 9
    assert manifest["target_policy"]["mode"] == "validated"
    assert manifest["target_policy"]["by_status"] == {"source_annotated": 62, QUARANTINED: 9}   # counts come from the table, not from the protocol


def test_the_label_comes_from_bail_target_not_from_the_loaders_outcome_column():
    table = build_target_status_table(n_bail=40, n_ildc=0)
    flipped = table.assign(outcome=table["outcome"].map({"bail_granted": "bail_denied", "bail_denied": "bail_granted"}))
    a, _, _ = admit_frame(table, PROTOCOL)
    b, _, _ = admit_frame(flipped, PROTOCOL)
    assert a.set_index("case_id")["label"].equals(b.set_index("case_id")["label"])


def test_a_table_without_target_status_is_refused():
    with pytest.raises(QuarantineError):
        admit_frame(build_target_status_table().drop(columns=["bail_target_status", "bail_target"]), PROTOCOL)


def test_an_ildc_row_forged_as_source_annotated_is_refused():
    table = build_target_status_table(n_bail=30, n_ildc=4)
    forged = table.copy()
    forged.loc[forged["source_dataset"] == "ildc", ["bail_target_status", "bail_target"]] = ["source_annotated", "bail_granted"]
    with pytest.raises(QuarantineError, match="ILDC"):
        admit_frame(forged, PROTOCOL)


def test_a_provisional_ai_status_is_never_a_target_and_is_left_out():
    table = build_target_status_table(n_bail=30, n_ildc=4)
    ai = table.copy()
    ai.loc[ai["source_dataset"] == "ildc", "bail_target_status"] = "ai_provisional"
    ai.loc[ai["source_dataset"] == "ildc", "bail_target"] = "bail_granted"          # even with a target filled in
    frame, _, manifest = admit_frame(ai, PROTOCOL)
    assert (frame["source_dataset"] == "bail1200").all() and manifest["excluded_by_status"] == {"ai_provisional": 4}
    candidates = pd.DataFrame({"case_id": ["ildc_1"], "reviewer_type": ["model"]})
    assert provisional_ai_reviews(candidates)["eligible_as_target"].eq(False).all()   # the AI path has no way to make a target


def test_a_human_adjudicated_row_is_usable_elsewhere_but_out_of_scope_for_this_phase_and_counted():
    table = build_target_status_table(n_bail=30, n_ildc=3)
    target = table.loc[table["source_dataset"] == "ildc", "case_id"].iloc[0]
    adj = pd.DataFrame([{"case_id": target, "adjudicated_bail_target": "bail_denied", "reviewer_kind": "human", "reviewer": "R1",
                         "adjudicated_on": "2026-12-01", "basis": "read the order", "protocol_id": "p", "protocol_sha256": "a" * 64,
                         "evidence_sha256": "b" * 64, "contract_version": CONTRACT}])
    attestation = {"contract_version": CONTRACT, "attester": "R1", "attester_role": "reviewer", "attested_on": "2026-12-02",
                   "statement": "I read the documents.", "protocol_sha256": "a" * 64, "adjudication_sha256": adjudication_digest(adj), "rows": 1}
    with_adjudication = apply_adjudications(table, adj, attestation=attestation)
    frame, _, manifest = admit_frame(with_adjudication, PROTOCOL)
    assert target not in set(frame["case_id"]) and (frame["source_dataset"] == "bail1200").all()
    assert manifest["rows_usable_but_out_of_phase_scope"] == 1
    assert manifest["out_of_phase_scope_by_status_and_source"] == {"adjudicated|ildc": 1}


def test_an_empty_admission_is_an_error_not_an_empty_experiment():
    table = build_target_status_table(n_bail=0, n_ildc=3, repeated_pairs=0)
    with pytest.raises(AdmissionError):
        admit_frame(table, PROTOCOL)


# ---- stable groups and conflicts -----------------------------------------------------------------------------------------------

def test_group_ids_are_content_hashes_independent_of_row_order_and_case_id():
    table = build_target_status_table(n_bail=30, n_ildc=0)
    a, _, _ = admit_frame(table, PROTOCOL)
    shuffled = table.sample(frac=1, random_state=3).reset_index(drop=True)
    b, _, _ = admit_frame(shuffled, PROTOCOL)
    assert a.set_index("case_id")["group_id"].equals(b.set_index("case_id")["group_id"].reindex(a["case_id"]))
    text = a["text"].iloc[0]
    expected = "g" + hashlib.sha256(text.strip().lower().encode("utf-8")).hexdigest()[:16]
    assert a["group_id"].iloc[0] == expected == stable_group_id(text.lower())


def test_identical_normalized_inputs_share_a_group_and_differences_in_whitespace_or_case_do_not_split_it():
    table = build_target_status_table(n_bail=20, n_ildc=0, repeated_pairs=0)
    clone = table.iloc[[0]].copy()
    clone["case_id"] = "bail1200_clone"
    clone["fact_summary"] = "  " + table["fact_summary"].iloc[0].upper().replace(" ", "   ") + " "
    frame, _, manifest = admit_frame(pd.concat([table, clone], ignore_index=True), PROTOCOL)
    groups = frame.groupby("group_id")["case_id"].apply(sorted)
    assert ["bail1200_0", "bail1200_clone"] in groups.tolist()
    assert manifest["groups"]["n_groups_with_repeated_input"] == 1


def test_conflicting_label_groups_are_reported_kept_whole_and_never_relabelled():
    table = build_target_status_table(n_bail=60, n_ildc=0, repeated_pairs=0, conflicting_pairs=2)
    frame, _, manifest = admit_frame(table, PROTOCOL)
    assert manifest["groups"]["n_conflicting_label_groups"] == 2
    for conflict in manifest["groups"]["conflicting_label_groups"]:
        assert conflict["labels"] == [0, 1]
        members = frame[frame["case_id"].isin(conflict["case_ids"])]
        assert sorted(members["label"]) == [0, 1]                               # both original labels kept
    folds = make_folds(frame, 5, 2026)
    assert len(check_folds(frame, folds, 5)) == 5                               # conflict groups stay whole inside a fold


# ---- folds: separation, order invariance, feasibility ----------------------------------------------------------------------------

def test_folds_have_zero_group_overlap_cover_every_case_once_and_balance_the_classes():
    frame, _, _ = admitted(n_bail=120, n_ildc=0, repeated_pairs=5)
    folds = make_folds(frame, 5, 2026)
    summary = check_folds(frame, folds, 5)
    assert folds["case_id"].is_unique and set(folds["fold"]) == set(range(5))
    assert all(s["group_overlap"] == 0 for s in summary)
    assert all(abs(s["granted_share_deviation"]) < 0.06 for s in summary)
    joined = frame.merge(folds[["case_id", "fold"]], on="case_id")
    assert (joined.groupby("group_id")["fold"].nunique() == 1).all()           # repeated inputs stay together


def test_fold_assignment_does_not_depend_on_row_order_and_follows_the_seed():
    frame, _, _ = admitted(n_bail=100, n_ildc=0)
    a = make_folds(frame, 5, 2026)
    b = make_folds(frame.sample(frac=1, random_state=11).reset_index(drop=True), 5, 2026)
    assert a.equals(b)
    assert folds_sha256(a, 5, 2026) == folds_sha256(b, 5, 2026)
    c = make_folds(frame, 5, 7)
    assert not a["fold"].equals(c["fold"]) and folds_sha256(a, 5, 2026) != folds_sha256(c, 5, 7)


def test_a_group_split_across_folds_is_caught():
    frame, _, _ = admitted(n_bail=60, n_ildc=0, repeated_pairs=3)
    folds = make_folds(frame, 5, 2026)
    pair = frame[frame.duplicated("group_id", keep=False)].sort_values("case_id")["case_id"].iloc[:2].tolist()
    current = folds.set_index("case_id")["fold"]
    broken = folds.copy()
    broken.loc[broken["case_id"] == pair[0], "fold"] = (current[pair[1]] + 1) % 5
    with pytest.raises(FoldError, match="more than one held-out fold"):
        check_folds(frame, broken, 5)


def test_a_fold_manifest_that_misses_or_repeats_a_case_is_caught():
    frame, _, _ = admitted(n_bail=60, n_ildc=0)
    folds = make_folds(frame, 5, 2026)
    with pytest.raises(FoldError, match="cover exactly"):
        check_folds(frame, folds.iloc[1:], 5)
    with pytest.raises(FoldError, match="more than once"):
        check_folds(frame, pd.concat([folds, folds.iloc[[0]]]), 5)


def test_too_few_groups_for_the_requested_folds_is_refused_not_silently_degraded():
    frame, _, _ = admitted(n_bail=12, n_ildc=0, repeated_pairs=0, grant_share=0.5)
    tiny = frame[frame["label"] == 1].head(3).pipe(lambda d: pd.concat([d, frame[frame["label"] == 0]]))
    with pytest.raises(FoldError, match="not feasible"):
        make_folds(tiny, 5, 2026)
