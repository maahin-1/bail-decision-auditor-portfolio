import pandas as pd
import pytest

from bail_auditor.awsdata.identity import add_order_uid
from bail_auditor.awsdata.review_frame import (
    FRAME_VERSION, CoverageError, anti_join, build_review_frame, headline_uids, manifest_digest, require_coverage, uid_hash,
    verify_frame_matches_manifest)


def features(n=40, courts=("Allahabad High Court", "High Court of Jharkhand"), statuses=None, extraction=None, sections=None):
    rows = []
    for i in range(n):
        court = courts[i % len(courts)]
        status = (statuses or {}).get(i, "false")
        rows.append(dict(cnr=f"c{i:03d}", court=court, bench="b1", year=2021 + (i % 3), decided=pd.Timestamp("2021-03-01") + pd.Timedelta(days=i),
                         mapped="granted" if i % 2 else "denied", bail_type="regular", sections=(sections or {}).get(i, "IPC:302"), n_chars=900,
                         custody_days=None, cancellation_status=status, cancellation_basis="heading_no_cue" if status == "false" else "x",
                         extraction_status=(extraction or {}).get(i, "parsed")))
    return pd.DataFrame(rows)


def test_the_frame_keeps_every_source_order_including_cue_positive_and_unknown_with_domain_flags():
    f = features(statuses={3: "true", 7: "unknown", 11: "true"}, sections={5: ""})                 # order 5: no crime type, so not headline-eligible
    frame, manifest = build_review_frame(f, source_label="synthetic")
    assert len(frame) == len(f) and manifest["frame_version"] == FRAME_VERSION and frame["order_uid"].is_unique
    assert manifest["cancellation_status_counts"] == {"false": 37, "true": 2, "unknown": 1}
    assert frame["in_source_population"].all()
    flagged = frame.set_index("order_uid")["in_headline"]
    uid = add_order_uid(f).set_index("cnr")["order_uid"]
    assert not flagged[uid["c003"]] and not flagged[uid["c007"]] and not flagged[uid["c005"]] and flagged[uid["c000"]]
    assert manifest["target_domains"]["headline"]["orders"] == 37 - 1 == int(frame["in_headline"].sum())
    assert manifest["membership_counts"] == {"in_headline": 36, "source_population_only": 4}
    assert manifest["human_plan"].startswith("unfrozen")


def test_a_frame_that_lacks_headline_orders_is_caught_by_the_anti_join():
    # the original defect: a review frame built from another table left out part of the headline population
    source = features(60, courts=("Allahabad High Court", "High Court of Jharkhand", "High Court of Kerala"))
    old = source[source["court"] != "High Court of Jharkhand"]                                    # a frame that never contained one court's orders
    headline, _ = headline_uids(source)
    missing = int(source[source["court"] == "High Court of Jharkhand"].shape[0])
    with pytest.raises(CoverageError, match=f"{missing} of {len(headline)}"):
        require_coverage(headline, add_order_uid(old)["order_uid"], what="headline vs old frame")
    result = anti_join(headline, add_order_uid(old)["order_uid"])
    assert result["target_not_in_frame"] == missing and not result["covered"]
    assert require_coverage(headline, add_order_uid(source)["order_uid"], what="same table")["covered"]


def test_comparison_domains_report_differences_in_both_directions():
    source = features(60, courts=("Allahabad High Court", "High Court of Jharkhand", "High Court of Kerala"))
    other = pd.concat([source[source["court"] != "High Court of Jharkhand"],
                       features(5, courts=("Bombay High Court",)).assign(cnr=lambda d: "x" + d["cnr"])], ignore_index=True)
    frame, manifest = build_review_frame(source, source_label="synthetic", comparison_domains={"older_frame": other})
    cmp = manifest["comparison_domains"]["older_frame"]
    jharkhand = int((source["court"] == "High Court of Jharkhand").sum())
    assert cmp["source_population_not_in_it"] == jharkhand == int((~frame["in_older_frame"]).sum())
    assert cmp["it_not_in_source_population"] == 5
    assert cmp["headline_not_in_it"] == int((frame["in_headline"] & ~frame["in_older_frame"]).sum()) and cmp["headline_not_in_it"] > 0


def test_unreadable_orders_stay_in_the_frame_with_a_reason_and_a_count():
    f = features(extraction={2: "pdf_unreadable", 9: "no_text", 4: "readable_no_section"})
    frame, manifest = build_review_frame(f, source_label="synthetic")
    assert len(frame) == 40
    reasons = frame.set_index("order_uid")["sampling_exclusion_reason"]
    assert (reasons != "").sum() == 2 and manifest["sampling_exclusions"]["orders"] == 2
    assert manifest["sampling_exclusions"]["by_reason"] == {"file_not_readable:pdf_unreadable": 1, "file_not_readable:no_text": 1}
    assert "population count" in manifest["sampling_exclusions"]["note"]
    assert "orders the review could not read" in manifest["claim_limit"]


def test_manifest_identity_hash_ignores_row_order_but_content_hash_sees_a_changed_measurement():
    f = features()
    _, a = build_review_frame(f, source_label="synthetic")
    _, shuffled = build_review_frame(f.sample(frac=1, random_state=3).reset_index(drop=True), source_label="synthetic")
    assert a["identity"]["order_uid_hash"] == shuffled["identity"]["order_uid_hash"]
    assert a["bound_content"]["sha256"] == shuffled["bound_content"]["sha256"] and a["manifest_sha256"] == shuffled["manifest_sha256"]
    changed = f.copy()
    changed.loc[changed.cnr == "c010", "cancellation_status"] = "true"                           # same identities, one measurement differs
    _, b = build_review_frame(changed, source_label="synthetic")
    assert b["identity"]["order_uid_hash"] == a["identity"]["order_uid_hash"]
    assert b["bound_content"]["sha256"] != a["bound_content"]["sha256"] and b["manifest_sha256"] != a["manifest_sha256"]


def test_recorded_population_is_compared_not_trusted_and_a_difference_is_reported():
    f = features(statuses={3: "true"})
    _, ok = build_review_frame(f, source_label="s", recorded_population={"orders_in_frame": 40, "eligible": 39})
    assert ok["reconciliation_with_recorded_population"]["agrees"] is True
    _, bad = build_review_frame(f, source_label="s", recorded_population={"orders_in_frame": 40, "eligible": 40})
    rec = bad["reconciliation_with_recorded_population"]
    assert rec["agrees"] is False and rec["recorded_eligible"] == 40 and rec["recomputed_eligible"] == 39
    _, none = build_review_frame(f, source_label="s")
    assert none["reconciliation_with_recorded_population"] is None


def test_the_inclusion_policy_changes_the_headline_domain_but_never_the_source_population():
    f = features(statuses={3: "true", 7: "unknown"})
    screened, m1 = build_review_frame(f, source_label="s")
    with_unknown, m2 = build_review_frame(f, source_label="s", policy="includes_unknown")
    assert len(screened) == len(with_unknown) == 40
    assert int(screened["in_headline"].sum()) == 38 and int(with_unknown["in_headline"].sum()) == 39
    assert m1["policy"]["inclusion_policy"] != m2["policy"]["inclusion_policy"]


def test_a_table_without_status_columns_or_with_duplicate_keys_is_refused():
    with pytest.raises(CoverageError):
        build_review_frame(features().drop(columns=["extraction_status"]), source_label="s")
    dup = pd.concat([features(3), features(3)], ignore_index=True)
    with pytest.raises(Exception):
        build_review_frame(dup, source_label="s")


def test_uid_hash_is_order_independent():
    assert uid_hash(["b", "a", "c"]) == uid_hash(["c", "b", "a", "a"])


# ----- Phase 1 review, item 2: the manifest binds the flags, the exclusions and its own digest -----

def built(**kwargs):
    f = features(statuses={3: "true", 7: "unknown"}, extraction={2: "pdf_unreadable"})
    other = features(10).assign(cnr=lambda d: "x" + d["cnr"])
    return build_review_frame(f, source_label="synthetic", comparison_domains={"older_frame": pd.concat([f.iloc[:25], other], ignore_index=True)},
                              comparison_inputs={"older_frame": {"file": "old.parquet", "file_sha256": "ab" * 32}}, **kwargs)


def test_a_flipped_membership_flag_or_exclusion_reason_is_detected_against_the_manifest():
    # the original defect: verify_frame_matches_manifest hashed the measurements only, so a flipped in_headline passed
    frame, manifest = built()
    verify_frame_matches_manifest(frame, manifest)
    verify_frame_matches_manifest(frame.sample(frac=1, random_state=2).reset_index(drop=True), manifest)         # row order is not content
    for column, row, value in (("in_headline", 0, not frame["in_headline"].iloc[0]), ("in_older_frame", 5, not frame["in_older_frame"].iloc[5]),
                               ("in_source_population", 4, False), ("sampling_exclusion_reason", 6, "file_not_readable:no_text"),
                               ("cancellation_status", 8, "true")):
        changed = frame.copy()
        changed.loc[changed.index[row], column] = value
        with pytest.raises(CoverageError):
            verify_frame_matches_manifest(changed, manifest)
    assert {"in_source_population", "in_headline", "sampling_exclusion_reason", "in_older_frame"} <= set(manifest["bound_content"]["columns"])


def test_a_manifest_edited_after_it_was_written_is_refused_even_when_a_count_is_changed_consistently():
    frame, manifest = built()
    edited = {**manifest, "membership_counts": {"in_headline": 3, "source_population_only": 37}}
    with pytest.raises(CoverageError, match="digest"):
        verify_frame_matches_manifest(frame, edited)                                                          # the digest no longer matches
    forged = {**edited, "manifest_sha256": manifest_digest(edited)}                                          # digest recomputed to match the edit
    with pytest.raises(CoverageError, match="membership_counts"):
        verify_frame_matches_manifest(frame, forged)                                                          # but the frame does not support the count
    comparison = {**manifest, "comparison_domains": {"older_frame": {**manifest["comparison_domains"]["older_frame"], "headline_not_in_it": 0}}}
    with pytest.raises(CoverageError, match="comparison"):
        verify_frame_matches_manifest(frame, {**comparison, "manifest_sha256": manifest_digest(comparison)})
    assert manifest["manifest_sha256"] == manifest_digest(manifest) and manifest["comparison_inputs"]["older_frame"]["file"] == "old.parquet"


def test_internally_inconsistent_flags_are_refused_even_if_the_manifest_was_rebuilt_to_match():
    frame, _ = built()
    bad = frame.copy()
    bad.loc[bad.index[0], "in_source_population"] = False
    _, manifest = built()
    with pytest.raises(CoverageError):
        verify_frame_matches_manifest(bad, manifest)
    unreadable = frame.copy()
    unreadable["sampling_exclusion_reason"] = ""                                                              # unreadable order with no reason
    with pytest.raises(CoverageError):
        verify_frame_matches_manifest(unreadable, manifest)


def test_a_v1_manifest_is_refused_for_new_work_and_names_what_it_did_not_bind():
    frame, manifest = built()
    legacy = {**manifest, "frame_version": "review_frame_v1"}
    with pytest.raises(CoverageError, match="did not bind membership flags"):
        verify_frame_matches_manifest(frame, legacy)
    assert FRAME_VERSION == "review_frame_v2"
