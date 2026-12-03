import pandas as pd
import pytest

from bail_auditor.awsdata import annotation as N
from bail_auditor.awsdata import sampling as S

PLAN = {"plan_id": "p1", "purpose": "test", "strata_columns": ["court"], "per_stratum": {"default": 3}, "reserve_per_stratum": 2, "seed": 7,
        "replacement_policy": "next reserve of the same stratum", "expected_margin_at_p": 0.9, "subgroup_minimum": 3,
        "pass_rule": "set by the reviewer", "abstain_rule": "set by the reviewer", "approved_by": "synthetic"}


def frame():
    status = ["false", "false", "false", "false", "true", "unknown"] * 2
    return pd.DataFrame({"order_uid": [f"o_{i:02d}" for i in range(12)], "court": ["K"] * 6 + ["J"] * 6, "cancellation_status": status,
                         "ref_type": "bail_application_regular"})


def draw(seed=7, base=None, **plan):
    base = frame() if base is None else base
    sample, report = S.draw(base, S.freeze({**PLAN, "seed": seed, **plan}, "2026-12-01"), bind_columns=["ref_type"])
    sample = sample.assign(order_excerpt=["text " + u for u in sample["order_uid"]], document_ref=["p/" + u + ".pdf" for u in sample["order_uid"]])
    sheet, key = N.make_sheet(sample, report["plan_sha256"], report["sample_id"])
    return sample, report, sheet, key


def bound(report, column="ref_type", base=None):
    """A reference column re-verified against the draw's frame, the only form a scorer accepts."""
    return S.bound_series(frame() if base is None else base, report, column)


def like(series, template):
    """A copy of `series` carrying the binding of `template` (a pandas operation may drop attrs)."""
    out = series.copy()
    out.attrs = dict(template.attrs)
    return out


def item(key, uid):
    return key.set_index("order_uid").at[uid, "item_id"]


def fill(sheet, rows, kind="human", reviewer="R1"):
    out = sheet.copy()
    for item_id, values in rows.items():
        i = out.index[out["item_id"] == item_id][0]
        for k, v in values.items():
            out.loc[i, k] = v
        out.loc[i, ["reviewer_id", "reviewer_kind", "reviewed_on", "full_document_used"]] = [reviewer, kind, "2026-12-01", "yes"]
    return out


def primaries(sample, court):
    return list(sample[(sample.stratum == court) & ~sample.is_reserve].sort_values("rank_in_stratum")["order_uid"])


def reserves(sample, court):
    return list(sample[(sample.stratum == court) & sample.is_reserve].sort_values("rank_in_stratum")["order_uid"])


def label_all(sheet, key, ledger, proceeding):
    """Human labels for every active item; `proceeding` maps order_uid to a proceeding_type (default: regular application)."""
    rows = {item(key, u): {"proceeding_type": proceeding.get(u, "bail_application_regular"), "multiple_or_partial_result": "no"} for u in ledger["active"]}
    return fill(sheet, rows)


def test_a_new_sheet_is_blank_blinded_keyed_separately_and_tied_to_its_draw():
    sample, report, sheet, key = draw()
    assert len(sheet) == len(sample) and (sheet[list(N.FIELDS)] == "").all().all()
    assert not ({"order_uid", "stratum", "is_reserve", "cancellation_status"} & set(sheet.columns))      # nothing that reveals the stratum or identity
    assert set(key["order_uid"]) == set(sample["order_uid"]) and (key["plan_sha256"] == report["plan_sha256"]).all()
    assert (sheet["sample_id"] == report["sample_id"]).all() and (key["sample_id"] == report["sample_id"]).all()
    assert all(i.startswith("item-" + report["sample_id"][:8]) for i in sheet["item_id"])               # an id from another sample cannot match
    # the sheet is a function of the sample, not of the row order of the table that carried it
    reordered = sample.sample(frac=1, random_state=5).reset_index(drop=True)
    again, again_key = N.make_sheet(reordered, report["plan_sha256"], report["sample_id"])
    assert again.equals(sheet) and again_key.equals(key)


def test_a_sample_carrying_a_model_or_rule_label_or_a_bad_sample_id_is_refused():
    sample, report, _, _ = draw()
    with pytest.raises(N.AnnotationError, match="must not see"):
        N.make_sheet(sample.assign(mapped_label="granted"), report["plan_sha256"], report["sample_id"])
    with pytest.raises(N.AnnotationError):
        N.make_sheet(sample.assign(rule_recovered=True), report["plan_sha256"], report["sample_id"])
    with pytest.raises(N.AnnotationError, match="sample_id"):
        N.make_sheet(sample, report["plan_sha256"], "abc")
    with pytest.raises(N.AnnotationError, match="repeated order_uid"):
        N.make_sheet(pd.concat([sample, sample.iloc[:1]]), report["plan_sha256"], report["sample_id"])


def test_validation_accepts_known_values_and_refuses_unknown_ones_and_missing_provenance():
    _, _, sheet, key = draw()
    first = sheet["item_id"].iloc[0]
    ok = fill(sheet, {first: {"proceeding_type": "bail_cancellation", "result_clarity": "clear", "act_sections": "IPC:302;NDPS:20(b)"}})
    assert N.validate_sheet(ok) == []
    assert any("unrecognised" in p for p in N.validate_sheet(fill(sheet, {first: {"bail_type": "maybe"}})))
    assert any("act_sections" in p for p in N.validate_sheet(fill(sheet, {first: {"act_sections": "section 302"}})))
    bare = sheet.copy()
    bare.loc[0, "proceeding_type"] = "bail_cancellation"
    problems = N.validate_sheet(bare)
    assert any("reviewer_kind" in p for p in problems) and any("reviewer_id" in p for p in problems)
    two = sheet.copy()
    two.loc[0, "sample_id"] = "x" * 64
    assert any("sample_id" in p for p in N.validate_sheet(two))


def test_unclear_legal_result_and_unreadable_evidence_are_separate_values():
    assert "unclear_legal_result" in N.FIELDS["result_clarity"] and "unreadable_evidence" in N.FIELDS["result_clarity"]


def test_a_model_read_row_can_never_pass_as_human():
    _, _, sheet, _ = draw()
    model = fill(sheet, {sheet["item_id"].iloc[0]: {"proceeding_type": "bail_cancellation"}}, kind="model", reviewer="model-x")
    assert N.validate_sheet(model) == []
    assert any("never counted as human" in p for p in N.validate_sheet(model, require_human=True))


def test_completeness_is_checked_only_when_asked():
    _, _, sheet, _ = draw()
    assert N.validate_sheet(sheet) == [] and any("incomplete" in p for p in N.validate_sheet(sheet, require_complete=True))


# ----- the probes from the AI review: each was a silent wrong answer before -----

def test_probe_the_cancellation_screen_cannot_be_compared_raw_with_proceeding_type():
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    labelled = label_all(sheet, key, ledger, {})
    with pytest.raises(N.AnnotationError, match="incompatible label spaces"):
        N.score_against(labelled, key, bound(report, "cancellation_status"), "proceeding_type", ledger=ledger, report=report)    # was: zero true positives


def test_probe_a_reserve_that_was_labelled_but_never_activated_is_not_scored():
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    spare = reserves(sample, "K")[0]
    filled = label_all(sheet, key, ledger, {})
    filled = fill(filled, {item(key, spare): {"proceeding_type": "bail_application_regular"}})        # someone labelled a reserve anyway
    out = N.score_against(filled, key, bound(report), "proceeding_type", ledger=ledger, report=report)
    assert out["n_scored"] == len(ledger["active"]) == 6 and out["accounting"]["labelled_but_inactive_excluded"] == 1


def test_probe_duplicate_keys_cannot_multiply_observations():
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    labelled = label_all(sheet, key, ledger, {})
    reference = bound(report)
    with pytest.raises(N.AnnotationError, match="the key has repeated item_id"):
        N.score_against(labelled, pd.concat([key, key.iloc[:1]], ignore_index=True), reference, "proceeding_type", ledger=ledger, report=report)
    with pytest.raises(N.AnnotationError, match="the key has repeated order_uid"):
        N.score_against(labelled, key.assign(order_uid=[key["order_uid"].iloc[1]] + list(key["order_uid"].iloc[1:])), reference, "proceeding_type",
                        ledger=ledger, report=report)
    with pytest.raises(N.AnnotationError, match="the sheet has repeated item_id"):
        N.score_against(pd.concat([labelled, labelled.iloc[:1]], ignore_index=True), key, reference, "proceeding_type", ledger=ledger, report=report)
    with pytest.raises(N.AnnotationError, match="repeated order_uid"):
        N.score_against(labelled, key, like(pd.concat([reference, reference.iloc[:1]]), reference), "proceeding_type", ledger=ledger, report=report)


def test_a_sheet_from_another_sample_never_joins_even_when_the_orders_and_counts_match():
    sample_a, report_a, sheet_a, key_a = draw(seed=7)
    sample_b, report_b, sheet_b, key_b = draw(seed=8)
    ledger_a = S.build_ledger(sample_a, report_a, set())
    labelled_b = label_all(sheet_b, key_b, S.build_ledger(sample_b, report_b, set()), {})
    reference = bound(report_a)
    assert set(sheet_a["item_id"]).isdisjoint(set(sheet_b["item_id"]))                           # ids carry the draw
    with pytest.raises(N.AnnotationError, match="different samples"):
        N.score_against(labelled_b, key_a, reference, "proceeding_type", ledger=ledger_a, report=report_a)
    with pytest.raises(N.AnnotationError, match="different samples"):
        N.score_against(label_all(sheet_a, key_a, ledger_a, {}), key_b, reference, "proceeding_type", ledger=ledger_a, report=report_a)
    # even an attacker-renamed sheet that reuses sample A's item ids but keeps sample B's id is refused
    forged = labelled_b.assign(sample_id=report_a["sample_id"])
    with pytest.raises(N.AnnotationError, match="same items|different samples|do not cover"):
        N.score_against(forged, key_a, reference, "proceeding_type", ledger=ledger_a, report=report_a)


def test_a_key_that_lacks_a_sheet_item_or_disagrees_with_the_ledger_is_refused():
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    reference = bound(report)
    labelled = label_all(sheet, key, ledger, {})
    with pytest.raises(N.AnnotationError, match="do not list the same items"):
        N.score_against(labelled, key.iloc[1:], reference, "proceeding_type", ledger=ledger, report=report)
    shorter = {**ledger, "items": ledger["items"][1:]}
    with pytest.raises(N.AnnotationError, match="does not reconcile"):
        N.score_against(labelled, key, reference, "proceeding_type", ledger=shorter, report=report)
    moved = key.copy()
    moved.loc[0, "stratum"] = "Z"                                                                  # the key says another stratum than the ledger
    with pytest.raises(N.AnnotationError, match="differs from the ledger"):
        N.score_against(labelled, moved, reference, "proceeding_type", ledger=ledger, report=report)


def test_scoring_against_a_same_space_reference_gives_confusion_and_excludes_model_rows_and_abstentions():
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    uids = sorted(ledger["active"])
    rows = {item(key, u): {"proceeding_type": "bail_application_regular"} for u in uids}
    rows[item(key, uids[1])] = {"proceeding_type": "bail_cancellation"}
    rows[item(key, uids[3])] = {"proceeding_type": "cannot_determine"}
    human = fill(sheet, rows)
    human.loc[human["item_id"] == item(key, uids[2]), "reviewer_kind"] = "model"                  # this one must not count as human
    out = N.score_against(human, key, bound(report), "proceeding_type", ledger=ledger, report=report)
    assert out["n_model_rows_excluded"] == 1 and out["n_abstained"] == 1 and out["n_scored"] == 4
    assert out["confusion"]["bail_cancellation"]["bail_application_regular"] == 1               # the reference missed a cancellation
    assert out["classes"]["bail_cancellation"]["sample_sensitivity"] == 0.0 and "no pooled interval" in out["design_note"]


def test_scoring_refuses_a_reviewed_order_with_no_reference_label():
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    labelled = label_all(sheet, key, ledger, {})
    reference = bound(report)
    with pytest.raises(N.AnnotationError, match="no reference label"):
        N.score_against(labelled, key, like(reference.iloc[:2], reference), "proceeding_type", ledger=ledger, report=report)


def test_the_effective_sample_follows_the_ledger_for_failures_and_activated_replacements():
    sample, report, sheet, key = draw()
    gone = primaries(sample, "K")[0]
    ledger = S.build_ledger(sample, report, {gone: "file not readable"})
    replacement = reserves(sample, "K")[0]
    assert replacement in ledger["active"] and gone not in ledger["active"]
    filled = label_all(sheet, key, ledger, {})
    filled = fill(filled, {item(key, gone): {"proceeding_type": "bail_application_regular"}})        # a label on the unusable item is not scored
    out = N.score_against(filled, key, bound(report), "proceeding_type", ledger=ledger, report=report)
    assert out["n_scored"] == 6 and out["accounting"]["labelled_but_inactive_excluded"] == 1
    assert out["accounting"]["ledger_counts"]["reserve_activated"] == 1


# ----- Phase 1 review, item 1: a ledger is re-derived wherever it is consumed -----

def consumers(sheet, other, key, ledger, report):
    """Every public consumer of a ledger, as a callable that must refuse a contradictory one."""
    screen = bound(report, "cancellation_status")
    reference = bound(report)
    return {
        "effective_rows": lambda: N.effective_rows(sheet, key, ledger, report=report),
        "verify_lineage": lambda: N.verify_lineage(sheet, key, ledger, report=report),
        "score_cancellation_screen": lambda: N.score_cancellation_screen(sheet, key, screen, ledger=ledger, ontology=N.PROPOSED_ONTOLOGY_V1, report=report),
        "score_against": lambda: N.score_against(sheet, key, reference, "proceeding_type", ledger=ledger, report=report),
        "agreement": lambda: N.agreement(sheet, other, "proceeding_type", key=key, ledger=ledger, report=report),
        "disagreements": lambda: N.disagreements(sheet, other, key=key, ledger=ledger, report=report),
        "ai_diagnostic": lambda: N.ai_diagnostic(sheet, key, ledger, other=other, report=report)}


def test_a_ledger_whose_active_list_was_forged_is_refused_by_every_consumer():
    # the original defect: an unused reserve UID appended to ledger['active'] (role still reserve_unused, zero activations) was scored
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    spare = next(r["order_uid"] for r in ledger["items"] if r["role"] == "reserve_unused")
    forged = {**ledger, "active": sorted(ledger["active"] + [spare])}
    labelled = label_all(sheet, key, forged, {})
    for name, call in consumers(labelled, labelled, key, forged, report).items():
        with pytest.raises(N.AnnotationError, match="does not reconcile"):
            call()
        assert name
    for name, call in consumers(labelled, labelled, key, ledger, report).items():                   # the honest ledger passes every consumer
        if name in ("score_against", "score_cancellation_screen"):
            continue                                                                                # (these two have their own label-space rules)
        call()


def test_a_ledger_with_a_forged_role_link_count_or_item_is_refused_by_the_scorers_and_the_agreement_paths():
    sample, report, sheet, key = draw()
    gone = primaries(sample, "K")[0]
    ledger = S.build_ledger(sample, report, {gone: "file not readable"})
    plain = S.build_ledger(sample, report, set())
    spare = next(r["order_uid"] for r in plain["items"] if r["role"] == "reserve_unused")
    usable = next(r["order_uid"] for r in plain["items"] if r["role"] == "primary_usable")
    flipped = {**plain, "items": [{**r, "role": "reserve_activated", "replaces": usable} if r["order_uid"] == spare else r for r in plain["items"]],
               "active": sorted(plain["active"] + [spare])}
    relinked = {**ledger, "items": [{**r, "replaced_by": spare} if r["order_uid"] == gone else r for r in ledger["items"]]}
    counted = {**plain, "counts": {**plain["counts"], "reserve_activated": 1}}
    dropped = {**plain, "items": plain["items"][:-1]}
    for broken in (flipped, relinked, counted, dropped):
        labelled = label_all(sheet, key, plain, {})
        for call in consumers(labelled, labelled, key, broken, report).values():
            with pytest.raises(N.AnnotationError, match="does not reconcile"):
                call()


def test_a_ledger_from_another_report_or_an_edited_report_is_refused():
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    labelled = label_all(sheet, key, ledger, {})
    _, other_report, _, _ = draw(seed=8)
    with pytest.raises(N.AnnotationError, match="different samples"):
        N.effective_rows(labelled, key, ledger, report=other_report)
    edited = {**report, "seed": 99}
    with pytest.raises(N.AnnotationError, match="does not reconcile"):
        N.effective_rows(labelled, key, ledger, report=edited)
    with pytest.raises(N.AnnotationError, match="report is required"):
        N.verify_lineage(labelled, key, ledger, report=None)


# ----- Phase 1 review, item 2: the reference is re-verified against the frame at scoring time -----

def test_a_changed_scored_field_or_membership_flag_is_caught_when_the_reference_is_built_and_an_unbound_reference_is_refused():
    base = frame().assign(in_headline=True)
    sample, report, sheet, key = draw(base=base)
    ledger = S.build_ledger(sample, report, set())
    labelled = label_all(sheet, key, ledger, {})
    screen = S.bound_series(base, report, "cancellation_status")
    assert N.score_cancellation_screen(labelled, key, screen, ledger=ledger, ontology=N.PROPOSED_ONTOLOGY_V1, report=report)["human_rows_only"]
    for column, value in (("cancellation_status", "true"), ("in_headline", False), ("ref_type", "bail_cancellation")):
        changed = base.copy()
        changed.loc[changed.index[2], column] = value
        with pytest.raises(S.PlanError, match="content_sha256"):
            S.bound_series(changed, report, "cancellation_status")                                 # the strata alone would not have noticed
    plain = base.set_index("order_uid")["cancellation_status"]                                      # a Series nobody verified against the draw
    with pytest.raises(N.AnnotationError, match="not bound"):
        N.score_cancellation_screen(labelled, key, plain, ledger=ledger, ontology=N.PROPOSED_ONTOLOGY_V1, report=report)
    with pytest.raises(N.AnnotationError, match="not bound"):
        N.score_against(labelled, key, base.set_index("order_uid")["ref_type"], "proceeding_type", ledger=ledger, report=report)
    _, other_report, _, _ = draw(seed=8, base=base)
    with pytest.raises(N.AnnotationError, match="not bound"):
        N.score_cancellation_screen(labelled, key, S.bound_series(base, other_report, "cancellation_status"), ledger=ledger,
                                    ontology=N.PROPOSED_ONTOLOGY_V1, report=report)                # verified, but against a different draw


# ----- Phase 1 review, item 3: no pooled interval in the generic scorer -----

def test_the_generic_scorer_emits_pooled_counts_and_per_stratum_intervals_and_no_pooled_interval():
    sample, report, sheet, key = draw(strata_columns=["court", "cancellation_status"], per_stratum={"default": 2}, reserve_per_stratum=1)
    ledger = S.build_ledger(sample, report, set())
    uids = sorted(ledger["active"])
    types = {u: ("bail_cancellation" if i % 3 == 0 else "bail_application_regular") for i, u in enumerate(uids)}
    labelled = label_all(sheet, key, ledger, types)
    out = N.score_against(labelled, key, bound(report), "proceeding_type", ledger=ledger, report=report)
    assert len(out["per_stratum"]) > 1                                                              # a multi-stratum sample
    for label, entry in out["classes"].items():
        assert set(entry) <= {"human_n", "reference_n", "true_positive", "sample_sensitivity", "sample_precision"}, (label, entry)
        assert not any("low" in k or "high" in k or k in ("sensitivity", "precision") for k in entry)
    assert out["classes"]["bail_cancellation"]["human_n"] == sum(t == "bail_cancellation" for t in types.values())
    intervals = [k for part in out["per_stratum"].values() for e in part["classes"].values() for k in e if "low" in k]
    assert intervals and all("one stratum only" in part["interval_scope"] for part in out["per_stratum"].values())
    assert sum(part["n_scored"] for part in out["per_stratum"].values()) == out["n_scored"]
    note = out["design_note"]
    assert "no pooled interval" in note and "no weighted estimator" in note
    assert not any(k in str(out["classes"]) for k in ("sens_low", "sens_high", "prec_low", "prec_high"))


# ----- Phase 1 review, item 4: agreement, disagreement and the AI diagnostic use the same validated effective sample -----

def test_a_duplicated_reader_item_is_refused_by_agreement_disagreements_and_the_ai_diagnostic():
    # the original defect: agreement joined on item_id only, so a repeated reader row was counted twice
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    a = label_all(sheet, key, ledger, {})
    dup = pd.concat([a, a.iloc[:1]], ignore_index=True)
    for first, second in ((dup, a), (a, dup)):
        with pytest.raises(N.AnnotationError, match="the sheet has repeated item_id"):
            N.agreement(first, second, "proceeding_type", key=key, ledger=ledger, report=report)
        with pytest.raises(N.AnnotationError, match="the sheet has repeated item_id"):
            N.disagreements(first, second, key=key, ledger=ledger, report=report)
    with pytest.raises(N.AnnotationError, match="the sheet has repeated item_id"):
        N.ai_diagnostic(dup, key, ledger, other=a, report=report)
    with pytest.raises(N.AnnotationError, match="the sheet has repeated item_id"):
        N.ai_diagnostic(a, key, ledger, other=dup, report=report)


def test_sheets_from_two_generations_cannot_be_compared():
    sample, report, sheet, key = draw(seed=7)
    sample_b, report_b, sheet_b, key_b = draw(seed=8)
    ledger = S.build_ledger(sample, report, set())
    a = label_all(sheet, key, ledger, {})
    b = label_all(sheet_b, key_b, S.build_ledger(sample_b, report_b, set()), {})
    with pytest.raises(N.AnnotationError, match="different samples"):
        N.agreement(a, b, "proceeding_type", key=key, ledger=ledger, report=report)
    with pytest.raises(N.AnnotationError, match="different samples"):
        N.disagreements(a, b, key=key, ledger=ledger, report=report)
    with pytest.raises(N.AnnotationError, match="different samples"):
        N.ai_diagnostic(a, key, ledger, other=b, report=report)
    renamed = b.assign(sample_id=report["sample_id"])                                                # another draw's items under this draw's id
    with pytest.raises(N.AnnotationError, match="same items"):
        N.agreement(a, renamed, "proceeding_type", key=key, ledger=ledger, report=report)


def test_an_inactive_reserve_is_excluded_from_agreement_the_dispute_queue_and_the_ai_diagnostic():
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    spare = reserves(sample, "K")[0]
    assert spare not in ledger["active"]
    rows_a = {item(key, u): {"bail_type": "regular"} for u in ledger["active"]} | {item(key, spare): {"bail_type": "regular"}}
    rows_b = {item(key, u): {"bail_type": "regular"} for u in ledger["active"]} | {item(key, spare): {"bail_type": "anticipatory"}}
    a, b = fill(sheet, rows_a, reviewer="R1"), fill(sheet, rows_b, reviewer="R2")
    info = N.agreement(a, b, "bail_type", key=key, ledger=ledger, report=report)
    assert info["n"] == len(ledger["active"]) == 6 and info["disagree"] == 0 and info["inactive_items_excluded"] == 1
    assert info["items_disagreeing"] == [] and sum(s["n"] for s in info["per_stratum"].values()) == 6 and "ci_low" not in info
    assert N.disagreements(a, b, key=key, ledger=ledger, report=report).empty                       # the reserve's dispute is not queued
    diag = N.ai_diagnostic(fill(sheet, rows_a, kind="model", reviewer="m1"), key, ledger, other=fill(sheet, rows_b, kind="model", reviewer="m2"), report=report)
    assert diag["labelled_active_items"] == 6 and diag["agreement_with_second_reader"]["bail_type"]["n"] == 6
    assert diag["agreement_with_second_reader"]["bail_type"]["inactive_items_excluded"] == 1


def test_a_primary_the_ledger_calls_unusable_is_not_in_the_agreement_either():
    sample, report, sheet, key = draw()
    gone = primaries(sample, "K")[0]
    ledger = S.build_ledger(sample, report, {gone: "file not readable"})
    rows = {item(key, u): {"bail_type": "regular"} for u in ledger["active"]} | {item(key, gone): {"bail_type": "anticipatory"}}
    other = {item(key, u): {"bail_type": "regular"} for u in ledger["active"]} | {item(key, gone): {"bail_type": "regular"}}
    info = N.agreement(fill(sheet, rows), fill(sheet, other, reviewer="R2"), "bail_type", key=key, ledger=ledger, report=report)
    assert info["n"] == 6 and info["disagree"] == 0 and info["inactive_items_excluded"] == 1


# ----- the cancellation screen through an explicit ontology -----

def screen_scenario(types_by_status):
    """Draw, then label active orders with a proceeding type according to their screen state."""
    sample, report, sheet, key = draw(strata_columns=["court", "cancellation_status"], per_stratum={"default": 2}, reserve_per_stratum=1)
    ledger = S.build_ledger(sample, report, set())
    screen = bound(report, "cancellation_status")
    proceeding = {}
    for uid in ledger["active"]:
        proceeding[uid] = types_by_status[screen[uid]][len([u for u in proceeding if screen[u] == screen[uid]]) % len(types_by_status[screen[uid]])]
    return sample, report, sheet, key, ledger, screen, label_all(sheet, key, ledger, proceeding)


def test_cancellation_misses_out_of_scope_sensitivity_and_precision_are_kept_apart():
    types = {"false": ["bail_application_regular", "bail_cancellation", "interim_bail_only", "cannot_determine"],
             "true": ["bail_cancellation", "bail_application_regular"], "unknown": ["bail_cancellation", "bail_application_regular"]}
    _, report, _, key, ledger, screen, labelled = screen_scenario(types)
    out = N.score_cancellation_screen(labelled, key, screen, ledger=ledger, ontology=N.PROPOSED_ONTOLOGY_V1, report=report)
    kept = out["by_screen_state"]["false"]
    missed = out["cancellation_misses_among_retained"]
    assert missed["misses"] == kept["cancellation_state"].get("cancellation", 0) and missed["undetermined"] == kept["cancellation_state"].get("undetermined", 0)
    assert missed["determinable"] + missed["undetermined"] == missed["retained_reviewed"] == kept["reviewed"]
    oos = out["out_of_scope_among_retained"]
    assert oos["out_of_scope"] == missed["misses"] + oos["of_which_not_cancellation"]                    # out of scope includes cancellations; the rest is separate
    assert oos["of_which_not_cancellation"] == kept["proceeding_type"].get("interim_bail_only", 0)
    sens = out["cancellation_sensitivity"]
    assert sens["human_confirmed_cancellations"] == sens["screen_true"] + sens["screen_false"] + sens["screen_unknown"] > 0
    assert out["screen_precision"]["flagged_reviewed"] == out["by_screen_state"]["true"]["reviewed"]
    assert out["ontology"]["status"].startswith("proposed") and "not approved" in out["ontology"]["status"] and out["human_rows_only"]
    assert "no pooled interval" in out["design_note"] or "per-stratum intervals only" in out["design_note"]
    for entry in out["per_stratum_retained"].values():
        assert set(entry) == {"cancellation_misses", "out_of_scope_retained"}


def test_no_human_confirmed_cancellation_means_undefined_sensitivity_not_one_hundred_percent():
    types = {"false": ["bail_application_regular"], "true": ["bail_application_regular"], "unknown": ["bail_application_regular"]}
    _, report, _, key, ledger, screen, labelled = screen_scenario(types)
    out = N.score_cancellation_screen(labelled, key, screen, ledger=ledger, ontology=N.PROPOSED_ONTOLOGY_V1, report=report)
    sens = out["cancellation_sensitivity"]
    assert sens["human_confirmed_cancellations"] == 0 and sens["sensitivity_unweighted_sample_proportion"] is None and "undefined" in sens["undefined_reason"]
    assert out["cancellation_misses_among_retained"]["misses"] == 0 and out["cancellation_misses_among_retained"]["determinable"] > 0


def test_unknown_and_undetermined_states_are_preserved_not_folded_into_a_binary():
    types = {"false": ["cannot_determine"], "true": ["cannot_determine"], "unknown": ["bail_cancellation"]}
    _, report, _, key, ledger, screen, labelled = screen_scenario(types)
    out = N.score_cancellation_screen(labelled, key, screen, ledger=ledger, ontology=N.PROPOSED_ONTOLOGY_V1, report=report)
    assert out["cancellation_misses_among_retained"]["determinable"] == 0 and out["cancellation_misses_among_retained"]["undetermined"] > 0
    assert out["cancellation_sensitivity"]["screen_unknown"] == out["by_screen_state"]["unknown"]["reviewed"] > 0
    assert out["screen_precision"]["determinable"] == 0


def test_an_ontology_must_map_every_proceeding_value_exactly_once_and_say_who_approved_it():
    broken = {**N.PROPOSED_ONTOLOGY_V1, "not_cancellation": N.PROPOSED_ONTOLOGY_V1["not_cancellation"][:-1]}
    with pytest.raises(N.AnnotationError, match="exactly once for the cancellation question"):
        N.validate_ontology(broken)
    twice = {**N.PROPOSED_ONTOLOGY_V1, "in_scope": N.PROPOSED_ONTOLOGY_V1["in_scope"] + ["bail_cancellation"]}
    with pytest.raises(N.AnnotationError, match="scope question"):
        N.validate_ontology(twice)
    with pytest.raises(N.AnnotationError, match="status"):
        N.validate_ontology({**N.PROPOSED_ONTOLOGY_V1, "status": ""})
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    with pytest.raises(N.AnnotationError):
        N.score_cancellation_screen(label_all(sheet, key, ledger, {}), key, bound(report, "cancellation_status"), ledger=ledger, ontology=broken, report=report)


def test_a_screen_with_other_values_or_missing_orders_or_duplicates_is_refused():
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    labelled = label_all(sheet, key, ledger, {})
    ok = bound(report, "cancellation_status")
    with pytest.raises(N.AnnotationError, match="not true, false or unknown"):
        N.score_cancellation_screen(labelled, key, like(ok.replace({"true": "bail_cancellation"}), ok), ledger=ledger, ontology=N.PROPOSED_ONTOLOGY_V1, report=report)
    with pytest.raises(N.AnnotationError, match="no screen value"):
        N.score_cancellation_screen(labelled, key, like(ok.iloc[:3], ok), ledger=ledger, ontology=N.PROPOSED_ONTOLOGY_V1, report=report)
    with pytest.raises(N.AnnotationError, match="repeated order_uid"):
        N.score_cancellation_screen(labelled, key, like(pd.concat([ok, ok.iloc[:1]]), ok), ledger=ledger, ontology=N.PROPOSED_ONTOLOGY_V1, report=report)


def test_model_rows_never_enter_the_human_cancellation_score_and_the_ai_diagnostic_cannot_satisfy_a_human_gate():
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    rows = {item(key, u): {"proceeding_type": "bail_cancellation"} for u in ledger["active"]}
    model = fill(sheet, rows, kind="model", reviewer="model-x")
    out = N.score_cancellation_screen(model, key, bound(report, "cancellation_status"), ledger=ledger, ontology=N.PROPOSED_ONTOLOGY_V1, report=report)
    assert out["accounting"]["active_reviewed_by_human"] == 0 and out["accounting"]["model_read_active_excluded"] == len(ledger["active"])
    assert out["cancellation_sensitivity"]["human_confirmed_cancellations"] == 0
    diag = N.ai_diagnostic(model, key, ledger, other=fill(sheet, rows, kind="model", reviewer="model-y"), report=report)
    assert diag["human_gate_satisfied"] is False and diag["population_claim"] is None and "never count as human" in diag["note"]
    assert diag["reviewer_kinds"] == {"model": len(ledger["active"])} and diag["agreement_with_second_reader"]["proceeding_type"]["agree"] == len(ledger["active"])


def test_two_reviewers_agreement_disagreement_queue_and_adjudication_with_provenance():
    sample, report, sheet, key = draw()
    ledger = S.build_ledger(sample, report, set())
    uids = sorted(ledger["active"])
    first, second = item(key, uids[0]), item(key, uids[1])
    a = fill(sheet, {first: {"bail_type": "regular"}, second: {"bail_type": "regular"}}, reviewer="R1")
    b = fill(sheet, {first: {"bail_type": "regular"}, second: {"bail_type": "anticipatory"}}, reviewer="R2")
    info = N.agreement(a, b, "bail_type", key=key, ledger=ledger, report=report)
    assert (info["n"], info["agree"], info["disagree"]) == (2, 1, 1) and info["items_disagreeing"] == [second] and "ci_low" not in info
    queue = N.disagreements(a, b, key=key, ledger=ledger, report=report)
    assert queue.to_dict("records") == [{"item_id": second, "field": "bail_type"}]
    decision = pd.DataFrame([{"item_id": second, "field": "bail_type", "value": "anticipatory", "adjudicator_id": "R3",
                              "adjudicated_on": "2026-12-05", "basis": "read the heading of the order"}])
    assert len(N.adjudicate(queue, decision)) == 1
    with pytest.raises(N.AnnotationError, match="still have no adjudication"):
        N.adjudicate(queue, decision.iloc[0:0])
    with pytest.raises(N.AnnotationError, match="not in dispute"):
        N.adjudicate(queue, pd.concat([decision, decision.assign(item_id=first)]))
    with pytest.raises(N.AnnotationError, match="empty basis"):
        N.adjudicate(queue, decision.assign(basis=""))
    with pytest.raises(N.AnnotationError, match="outside the allowed"):
        N.adjudicate(queue, decision.assign(value="whatever"))
