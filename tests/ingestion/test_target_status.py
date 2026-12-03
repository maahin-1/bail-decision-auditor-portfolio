import pandas as pd
import pytest

from bail_auditor.ingestion.target_status import (
    ADJUDICATED, AI_PROVISIONAL, CONTRACT, QUARANTINED, SOURCE_ANNOTATED, ProvenanceError, QuarantineError, add_target_status,
    adjudication_digest, apply_adjudications, provisional_ai_reviews, require_validated_targets, target_diff, validated_rows)


def unified():
    return pd.DataFrame({
        "case_id": ["bail_1", "bail_2", "ildc_10", "ildc_11"], "source_dataset": ["bail1200", "bail1200", "ildc", "ildc"],
        "outcome": ["bail_granted", "bail_denied", "bail_granted", "bail_denied"], "fact_summary": ["a", "b", "c", "d"],
    })


def raw():
    return pd.DataFrame({"name": [10, 11], "label": [1, 0], "text": ["x", "y"]})


def test_original_label_and_inference_are_kept_apart_and_ildc_is_quarantined():
    out = add_target_status(unified(), raw())
    ildc = out[out.source_dataset == "ildc"]
    assert list(ildc["source_label"]) == [1, 0]                        # the original ILDC label, untouched
    assert list(ildc["inferred_bail_target"]) == ["bail_granted", "bail_denied"]
    assert ildc["bail_target"].isna().all() and (ildc["bail_target_status"] == QUARANTINED).all()
    assert "appeal accepted" in ildc["bail_target_provenance"].iloc[0] and "not verified" in ildc["bail_target_provenance"].iloc[0]
    bail = out[out.source_dataset == "bail1200"]
    assert list(bail["bail_target"]) == ["bail_granted", "bail_denied"] and (bail["bail_target_status"] == SOURCE_ANNOTATED).all()
    assert list(out["outcome"]) == list(unified()["outcome"])          # the historical column is not edited


def test_validated_rows_drop_the_quarantined_ones_and_count_them():
    kept, counts = validated_rows(add_target_status(unified(), raw()))
    assert list(kept["case_id"]) == ["bail_1", "bail_2"]
    assert counts == {"rows": 4, "kept": 2, "excluded": 2, "by_status": {SOURCE_ANNOTATED: 2, QUARANTINED: 2}}


def test_a_table_without_target_status_is_refused():
    with pytest.raises(QuarantineError):
        validated_rows(unified())
    with pytest.raises(QuarantineError):
        require_validated_targets(unified())


def test_require_refuses_a_frame_that_still_holds_quarantined_rows():
    table = add_target_status(unified(), raw())
    with pytest.raises(QuarantineError, match="2 rows"):
        require_validated_targets(table)
    require_validated_targets(validated_rows(table)[0])


PROTOCOL = "a" * 64
EVIDENCE = "b" * 64


def adjudication(**override):
    row = {"case_id": "ildc_10", "adjudicated_bail_target": "bail_denied", "reviewer_kind": "human", "reviewer": "R1",
           "adjudicated_on": "2026-12-01", "basis": "read the operative order", "protocol_id": "ildc_adjudication_v1",
           "protocol_sha256": PROTOCOL, "evidence_sha256": EVIDENCE, "contract_version": CONTRACT}
    row.update(override)
    return pd.DataFrame([row])


def attestation(adj, **override):
    record = {"contract_version": CONTRACT, "attester": "Reviewer R1", "attester_role": "domain reviewer", "attested_on": "2026-12-02",
              "statement": "I read the full documents for these case_ids and recorded the operative order.",
              "protocol_sha256": PROTOCOL, "adjudication_sha256": adjudication_digest(adj), "rows": len(adj)}
    record.update(override)
    return record


def human_backed(table=None):
    adj = adjudication()
    return apply_adjudications(table if table is not None else add_target_status(unified(), raw()), adj, attestation=attestation(adj))


def test_a_human_backed_adjudication_with_full_provenance_makes_a_row_usable_and_keeps_the_audit_trail():
    out = human_backed()
    row = out[out.case_id == "ildc_10"].iloc[0]
    assert row.bail_target == "bail_denied" and row.bail_target_status == ADJUDICATED
    assert row.adjudication_contract == CONTRACT and row.adjudication_reviewer_kind == "human"
    assert row.adjudication_protocol_sha256 == PROTOCOL and row.adjudication_evidence_sha256 == EVIDENCE
    assert len(row.adjudication_attestation_sha256) == 64 and "R1" in row.bail_target_provenance and "Reviewer R1" in row.bail_target_provenance
    assert row.inferred_bail_target == "bail_granted" and row.source_label == 1      # earlier values stay
    kept, report = validated_rows(out)
    assert list(kept["case_id"]) == ["bail_1", "bail_2", "ildc_10"]
    assert report["adjudication_provenance"]["contract"] == CONTRACT and report["adjudication_provenance"]["rows"] == 1
    assert "does not authenticate" in report["adjudication_provenance"]["note"]


@pytest.mark.parametrize("kind", ["model", "ai", "MODEL ", "unknown", "agent", "human_reviewed_by_model"])
def test_a_model_or_unknown_reviewer_kind_cannot_reach_the_human_backed_path_even_with_valid_looking_fields(kind):
    # the original defect: reviewer, date and basis strings were enough for a model's row to become validated supervision
    table = add_target_status(unified(), raw())
    before = validated_rows(table)[1]["kept"]
    adj = adjudication(reviewer_kind=kind)
    with pytest.raises(ProvenanceError, match="reviewer_kind"):
        apply_adjudications(table, adj, attestation=attestation(adj))
    assert validated_rows(table)[1]["kept"] == before                                  # nothing became usable


@pytest.mark.parametrize("drop", ["reviewer_kind", "protocol_sha256", "evidence_sha256", "protocol_id", "contract_version"])
def test_missing_provenance_columns_are_refused_not_defaulted_to_human(drop):
    adj = adjudication().drop(columns=[drop])
    with pytest.raises(ProvenanceError, match=drop):
        apply_adjudications(add_target_status(unified(), raw()), adj, attestation={})


@pytest.mark.parametrize("bad", [{"reviewer_kind": ""}, {"reviewer": " "}, {"basis": ""}, {"protocol_sha256": "xyz"}, {"evidence_sha256": "A" * 64},
                                 {"contract_version": "v0"}, {"adjudicated_bail_target": "other"}])
def test_incomplete_or_malformed_provenance_fields_are_refused(bad):
    adj = adjudication(**bad)
    with pytest.raises(ProvenanceError):
        apply_adjudications(add_target_status(unified(), raw()), adj, attestation=attestation(adj))


@pytest.mark.parametrize("bad", [{"case_id": "nope"}, {"case_id": "bail_1"}])
def test_misdirected_adjudications_are_refused(bad):
    adj = adjudication(**bad)
    with pytest.raises(ValueError):
        apply_adjudications(add_target_status(unified(), raw()), adj, attestation=attestation(adj))


def test_an_ai_candidate_file_is_refused_even_with_every_adjudication_field_and_a_human_reviewer_kind():
    # the real AI schema (artifacts/review/ai_validation_*/ildc/ai_candidate_review.jsonl), with human-looking fields added
    ai = adjudication(reviewer_type="model", ai_reviewer="/root/ai_ildc_review", human_validated=False, production_eligible=False,
                      review_status="close_read", candidate_binary_bail_target="bail_denied")
    with pytest.raises(ProvenanceError, match="AI candidate file"):
        apply_adjudications(add_target_status(unified(), raw()), ai, attestation=attestation(ai))
    renamed = adjudication(triage_flags="{}")                                           # one AI-only field is enough
    with pytest.raises(ProvenanceError, match="AI candidate file"):
        apply_adjudications(add_target_status(unified(), raw()), renamed, attestation=attestation(renamed))


def test_provisional_ai_review_is_its_own_class_and_never_a_target():
    candidates = pd.DataFrame({"case_id": ["ildc_10"], "reviewer_type": ["model"], "human_validated": [False], "production_eligible": [False],
                               "candidate_binary_bail_target": ["bail_denied"]})
    out = provisional_ai_reviews(candidates)
    assert out["provenance_class"].iloc[0] == AI_PROVISIONAL and not out["eligible_as_target"].iloc[0]
    assert "bail_target" not in out.columns
    with pytest.raises(ProvenanceError):                                                # it cannot be applied as an adjudication
        apply_adjudications(add_target_status(unified(), raw()), out, attestation={})
    for claim in ({"human_validated": [True]}, {"production_eligible": [True]}, {"reviewer_type": ["human"]}):
        with pytest.raises(ProvenanceError):
            provisional_ai_reviews(candidates.assign(**claim))


@pytest.mark.parametrize("mutate", [
    lambda a: None,                                                                     # no attestation at all
    lambda a: {**a, "adjudication_sha256": "0" * 64},                                   # attests a different file
    lambda a: {**a, "rows": 5},
    lambda a: {**a, "protocol_sha256": "c" * 64},                                       # a different protocol than the rows name
    lambda a: {**a, "attester": ""},
    lambda a: {**a, "statement": None},
    lambda a: {**a, "contract_version": "v0"},
    lambda a: {k: v for k, v in a.items() if k != "attested_on"},
])
def test_the_attestation_must_exist_and_match_the_file(mutate):
    adj = adjudication()
    with pytest.raises(ProvenanceError):
        apply_adjudications(add_target_status(unified(), raw()), adj, attestation=mutate(attestation(adj)))


def test_editing_the_file_after_it_was_attested_is_detected():
    adj = adjudication()
    record = attestation(adj)
    edited = adjudication(adjudicated_bail_target="bail_granted")
    with pytest.raises(ProvenanceError, match="content hash"):
        apply_adjudications(add_target_status(unified(), raw()), edited, attestation=record)


def test_the_attestation_is_required_by_signature_not_only_by_convention():
    with pytest.raises(TypeError):
        apply_adjudications(add_target_status(unified(), raw()), adjudication())      # keyword-only, no default


def test_a_hand_edited_table_that_says_adjudicated_without_provenance_is_refused_by_validated_rows():
    # a CSV can be edited: status and target set by hand, no provenance columns
    table = add_target_status(unified(), raw())
    forged = table.copy()
    forged.loc[forged.case_id == "ildc_10", ["bail_target", "bail_target_status"]] = ["bail_denied", ADJUDICATED]
    with pytest.raises(QuarantineError, match="missing provenance is never read as human"):
        validated_rows(forged)
    with pytest.raises(QuarantineError):
        require_validated_targets(forged)


@pytest.mark.parametrize("column,value", [("adjudication_reviewer_kind", "model"), ("adjudication_contract", "v0"),
                                           ("adjudication_protocol_sha256", "n/a"), ("adjudication_evidence_sha256", None),
                                           ("adjudication_attestation_sha256", "short")])
def test_a_table_whose_adjudicated_row_carries_bad_provenance_is_refused(column, value):
    forged = human_backed().copy()
    forged[column] = forged[column].astype(object)
    forged.loc[forged.case_id == "ildc_10", column] = value
    with pytest.raises(QuarantineError):
        validated_rows(forged)


def test_an_ildc_row_cannot_be_made_usable_by_relabelling_it_source_annotated():
    forged = add_target_status(unified(), raw())
    forged.loc[forged.case_id == "ildc_10", ["bail_target", "bail_target_status"]] = ["bail_granted", SOURCE_ANNOTATED]
    with pytest.raises(QuarantineError, match="ILDC has no bail annotation"):
        validated_rows(forged)


def test_every_ildc_row_stays_quarantined_after_rejected_attempts_and_a_provisional_ai_review():
    table = add_target_status(unified(), raw())
    model = adjudication(reviewer_kind="model")
    with pytest.raises(ProvenanceError):
        apply_adjudications(table, model, attestation=attestation(model))
    provisional_ai_reviews(pd.DataFrame({"case_id": ["ildc_10", "ildc_11"], "reviewer_type": ["model"] * 2}))
    kept, report = validated_rows(table)
    assert (table[table.source_dataset == "ildc"]["bail_target_status"] == QUARANTINED).all()
    assert report["by_status"] == {SOURCE_ANNOTATED: 2, QUARANTINED: 2} and report["kept"] == 2 and "ildc_10" not in set(kept["case_id"])


def test_a_loader_outcome_that_disagrees_with_the_raw_label_is_refused():
    with pytest.raises(ValueError, match="disagrees"):
        add_target_status(unified(), pd.DataFrame({"name": [10, 11], "label": [0, 0]}))


def test_diff_reports_rows_unchanged_and_usability_changed():
    old = unified()
    diff = target_diff(old, add_target_status(old, raw()))
    assert diff["rows_before"] == diff["rows_after"] == 4 and diff["outcome_column_unchanged"]
    assert diff["by_source"]["ildc"] == {"rows": 2, "usable_as_validated_target": 0, "quarantined": 2, "adjudicated": 0}
    assert diff["by_source"]["bail1200"]["usable_as_validated_target"] == 2


def test_overlapping_raw_splits_with_the_same_label_are_one_row_but_conflicts_are_refused():
    twice = pd.concat([raw(), raw().iloc[:1]], ignore_index=True)
    assert len(add_target_status(unified(), twice)) == 4
    conflict = pd.concat([raw(), pd.DataFrame({"name": [10], "label": [0], "text": ["z"]})], ignore_index=True)
    with pytest.raises(ValueError, match="conflicting labels"):
        add_target_status(unified(), conflict)
