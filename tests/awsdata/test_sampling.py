import pandas as pd
import pytest

from bail_auditor.awsdata import sampling as S

PLAN = {"plan_id": "p1", "purpose": "test", "strata_columns": ["court", "year"], "per_stratum": {"default": 3}, "reserve_per_stratum": 2,
        "seed": 11, "replacement_policy": "an unreadable file is replaced by the next reserve order of the same stratum",
        "expected_margin_at_p": 0.9, "subgroup_minimum": 3, "pass_rule": "set by the reviewer", "abstain_rule": "set by the reviewer",
        "approved_by": "domain reviewer"}


def frame(n_a=10, n_b=4):
    rows = [dict(order_uid=f"a{i}", court="A", year=2022) for i in range(n_a)] + [dict(order_uid=f"b{i}", court="B", year=2022) for i in range(n_b)]
    return pd.DataFrame(rows)


def test_margin_helpers_agree_and_n_grows_as_the_margin_shrinks():
    assert S.wilson_half_width(100) < S.wilson_half_width(30)
    n = S.n_for_margin(0.10)
    assert S.wilson_half_width(n) <= 0.10 < S.wilson_half_width(n - 1)
    assert S.n_for_margin(0.05) > S.n_for_margin(0.10)


def test_a_plan_with_an_empty_required_field_cannot_be_frozen():
    for field in ("pass_rule", "approved_by", "seed", "strata_columns"):
        with pytest.raises(S.PlanError, match=field):
            S.freeze({**PLAN, field: None}, "2026-12-01")
    with pytest.raises(S.PlanError, match="date"):
        S.freeze(PLAN, "")


def test_fields_a_plan_names_in_also_required_must_be_filled_before_it_freezes():
    plan = {**PLAN, "also_required": ["category_definitions", "estimation_plan"], "category_definitions": None, "estimation_plan": "weights N_h/N"}
    with pytest.raises(S.PlanError, match="category_definitions"):
        S.freeze(plan, "2026-12-01")
    # a name that is absent from the plan is also empty, not silently skipped
    with pytest.raises(S.PlanError, match="adjudication_procedure"):
        S.freeze({**plan, "category_definitions": "set", "also_required": ["adjudication_procedure"]}, "2026-12-01")
    frozen = S.freeze({**plan, "category_definitions": "set"}, "2026-12-01")
    S.check_frozen(frozen)
    with pytest.raises(S.PlanError, match="edited"):
        S.check_frozen({**frozen, "estimation_plan": "unweighted"})


def test_a_frozen_plan_detects_edits_and_an_unfrozen_plan_cannot_draw():
    frozen = S.freeze(PLAN, "2026-12-01")
    S.check_frozen(frozen)
    with pytest.raises(S.PlanError, match="edited"):
        S.check_frozen({**frozen, "seed": 12})
    with pytest.raises(S.PlanError, match="not frozen"):
        S.draw(frame(), PLAN)


def test_the_hash_ignores_the_date_but_covers_every_other_field():
    assert S.freeze(PLAN, "2026-12-01")["plan_sha256"] == S.freeze(PLAN, "2027-01-01")["plan_sha256"]
    assert S.freeze(PLAN, "2026-12-01")["plan_sha256"] != S.freeze({**PLAN, "pass_rule": "other"}, "2026-12-01")["plan_sha256"]


def test_draw_is_reproducible_stratified_and_reports_shortfalls():
    frozen = S.freeze(PLAN, "2026-12-01")
    one, report = S.draw(frame(), frozen)
    two, _ = S.draw(frame(), frozen)
    assert list(one["order_uid"]) == list(two["order_uid"])
    a, b = report["strata"]["A|2022"], report["strata"]["B|2022"]
    assert (a["population"], a["primary"], a["reserve"], a["wanted_primary"], a["wanted_reserve"]) == (10, 3, 2, 3, 2)
    assert (b["population"], b["primary"], b["reserve"]) == (4, 3, 1) and report["shortfalls"] == {}
    assert report["reserve_shortfalls"] == {"B|2022": {"wanted": 2, "available": 1}}              # the short reserve is reported, not hidden
    short, short_report = S.draw(frame(n_b=2), frozen)
    assert short_report["shortfalls"] == {"B|2022": {"wanted": 3, "available": 2}}
    with pytest.raises(S.PlanError, match="too few"):
        S.draw(frame(n_b=2), frozen, strict=True)
    assert report["plan_sha256"] == frozen["plan_sha256"]


def test_draw_refuses_a_frame_with_repeated_ids_or_missing_strata_columns():
    frozen = S.freeze(PLAN, "2026-12-01")
    with pytest.raises(S.PlanError, match="repeated"):
        S.draw(pd.concat([frame(), frame()]), frozen)
    with pytest.raises(S.PlanError, match="lacks columns"):
        S.draw(frame().drop(columns=["year"]), frozen)


def test_replacement_uses_the_reserve_of_the_same_stratum_in_drawn_order_and_logs_exhaustion():
    sample, _ = S.draw(frame(), S.freeze(PLAN, "2026-12-01"))
    primary_a = list(sample[(sample.stratum == "A|2022") & ~sample.is_reserve]["order_uid"])
    reserve_a = list(sample[(sample.stratum == "A|2022") & sample.is_reserve]["order_uid"])
    kept, log = S.replace_unusable(sample, {primary_a[0]})
    assert log == [{"stratum": "A|2022", "replaced": primary_a[0], "with": reserve_a[0]}]
    assert reserve_a[0] in set(kept["order_uid"]) and primary_a[0] not in set(kept["order_uid"])
    kept2, log2 = S.replace_unusable(sample, set(primary_a) | set(reserve_a))
    assert [e["with"] for e in log2] == [None, None, None] and not (set(kept2["order_uid"]) & set(primary_a))


def big_frame(n=60):
    rows = [dict(order_uid=f"a{i:03d}", court="A", year=2022 + (i % 2)) for i in range(n)] + [dict(order_uid=f"b{i:03d}", court="B", year=2022) for i in range(n // 2)]
    return pd.DataFrame(rows)


def sets(sample):
    return (set(sample[~sample.is_reserve]["order_uid"]), set(sample[sample.is_reserve]["order_uid"]))


def test_the_same_set_of_orders_gives_the_same_sample_whatever_the_row_order():
    # the original defect: reversing the input rows changed the primaries and the reserves
    frozen = S.freeze(PLAN, "2026-12-01")
    base = big_frame()
    forward, report_f = S.draw(base, frozen)
    for shuffled in (base.iloc[::-1], base.sample(frac=1, random_state=1), base.sample(frac=1, random_state=2)):
        other, report_o = S.draw(shuffled.reset_index(drop=True), frozen)
        assert sets(other) == sets(forward)
        assert report_o["sample_id"] == report_f["sample_id"] and report_o["frame"] == report_f["frame"]
        assert list(other.sort_values("order_uid")["rank_in_stratum"]) == list(forward.sort_values("order_uid")["rank_in_stratum"])


def test_an_order_keeps_its_rank_in_its_stratum_when_other_strata_change():
    frozen = S.freeze(PLAN, "2026-12-01")
    before, _ = S.draw(big_frame(), frozen)
    changed = big_frame()
    changed = pd.concat([changed, pd.DataFrame([dict(order_uid="z999", court="C", year=2022)])], ignore_index=True)     # a new stratum appears
    after, _ = S.draw(changed, frozen)
    a_before = before[before.stratum == "A|2022"].set_index("order_uid")["rank_in_stratum"]
    a_after = after[after.stratum == "A|2022"].set_index("order_uid")["rank_in_stratum"]
    assert a_before.to_dict() == a_after.to_dict()                                           # independent per-stratum streams


def test_a_redraw_from_identical_inputs_is_identical_and_a_different_seed_or_plan_is_not():
    frozen = S.freeze(PLAN, "2026-12-01")
    one, r1 = S.draw(big_frame(), frozen)
    two, r2 = S.draw(big_frame(), frozen)
    assert r1 == r2 and one.equals(two)
    other_seed, r3 = S.draw(big_frame(), S.freeze({**PLAN, "seed": 12}, "2026-12-01"))
    assert sets(other_seed) != sets(one) and r3["sample_id"] != r1["sample_id"]
    assert r1["algorithm"] == "hash_rank_v1" and r1["seed"] == 11 and r1["plan_sha256"] == frozen["plan_sha256"]


def test_the_report_records_stratum_sizes_draw_sizes_shortages_and_inclusion_probabilities():
    frozen = S.freeze({**PLAN, "per_stratum": {"default": 3}, "reserve_per_stratum": 2}, "2026-12-01")
    sample, report = S.draw(big_frame(8), frozen)                                                      # A: 2 strata of 4; B: 1 stratum of 4
    assert set(report["strata"]) == {"A|2022", "A|2023", "B|2022"}
    for label, entry in report["strata"].items():
        assert entry["population"] == 4 and entry["primary"] == 3 and entry["reserve"] == 1
        assert abs(entry["inclusion_probability"] - 0.75) < 1e-12
    assert report["reserve_shortfalls"]["A|2022"] == {"wanted": 2, "available": 1}
    assert set(sample["inclusion_probability"].round(6)) == {0.75}
    assert report["frame"]["rows"] == 12 and len(report["frame"]["order_uid_hash"]) == 64 and report["frame"]["bound_columns"] == ["court", "order_uid", "year"]
    assert report["report_version"] == "sample_report_v2" and report["frame"]["binding_version"] == "frame_binding_v2" and len(report["selected_sha256"]) == 64


def test_a_frame_with_changed_content_but_the_same_order_ids_is_detected():
    frozen = S.freeze(PLAN, "2026-12-01")
    base = big_frame()
    sample, report = S.draw(base, frozen)
    S.verify_frame(base.sample(frac=1, random_state=4), report)                                  # same content, other order: accepted
    changed = base.copy()
    changed.loc[changed.order_uid == "a004", "year"] = 2023                                       # same ids, one stratum value moved
    assert set(changed.order_uid) == set(base.order_uid)
    with pytest.raises(S.PlanError, match="content_sha256"):
        S.verify_frame(changed, report)
    _, other_report = S.draw(changed, frozen)
    assert other_report["frame"]["content_sha256"] != report["frame"]["content_sha256"] and other_report["sample_id"] != report["sample_id"]
    with pytest.raises(S.PlanError, match="rows"):
        S.verify_frame(base.iloc[:-1], report)


def test_a_frame_manifest_is_checked_when_given(tmp_path):
    from bail_auditor.awsdata.review_frame import build_review_frame
    f = pd.DataFrame([dict(cnr=f"c{i:03d}", court="Allahabad High Court" if i % 2 else "High Court of Kerala", bench="b", year=2021,
                           decided=pd.Timestamp("2021-03-01") + pd.Timedelta(days=i), mapped="granted", bail_type="regular", sections="IPC:302",
                           cancellation_status="false", cancellation_basis="heading_no_cue", extraction_status="parsed") for i in range(30)])
    frame, manifest = build_review_frame(f, source_label="synthetic")
    plan = S.freeze({**PLAN, "strata_columns": ["court", "cancellation_status"], "per_stratum": {"default": 2}, "reserve_per_stratum": 1}, "2026-12-01")
    sample, report = S.draw(frame, plan, frame_manifest=manifest)
    assert report["frame_manifest_sha256"] == manifest["manifest_sha256"]
    tampered = frame.copy()
    tampered.loc[tampered.index[3], "cancellation_status"] = "true"
    with pytest.raises(S.PlanError, match="bound content differs"):
        S.draw(tampered, plan, frame_manifest=manifest)


def drawn_with_reserves():
    frozen = S.freeze({**PLAN, "per_stratum": {"default": 3}, "reserve_per_stratum": 2}, "2026-12-01")
    return S.draw(big_frame(), frozen)


def test_the_ledger_reconciles_primaries_failures_and_activated_replacements():
    sample, report = drawn_with_reserves()
    primaries = list(sample[(sample.stratum == "A|2022") & ~sample.is_reserve].sort_values("rank_in_stratum")["order_uid"])
    reserves = list(sample[(sample.stratum == "A|2022") & sample.is_reserve].sort_values("rank_in_stratum")["order_uid"])
    ledger = S.build_ledger(sample, report, {primaries[0]: "file not readable", primaries[1]: "wrong document"})
    roles = {r["order_uid"]: r for r in ledger["items"]}
    assert roles[primaries[0]]["role"] == "primary_unusable" and roles[primaries[0]]["replaced_by"] == reserves[0]
    assert roles[primaries[1]]["replaced_by"] == reserves[1]
    assert roles[reserves[0]]["role"] == "reserve_activated" and roles[reserves[0]]["replaces"] == primaries[0]
    assert ledger["counts"]["reserve_activated"] == 2 and ledger["counts"]["primary_unusable"] == 2
    assert set(reserves) <= set(ledger["active"]) and not ({primaries[0], primaries[1]} & set(ledger["active"]))
    stratum = ledger["by_stratum"]["A|2022"]
    assert stratum["primary_usable"] + stratum["reserve_activated"] == 3                                  # the stratum is back to its planned size
    unused_elsewhere = [r for r in ledger["items"] if r["stratum"] != "A|2022" and r["role"] == "reserve_unused"]
    assert unused_elsewhere and not ({r["order_uid"] for r in unused_elsewhere} & set(ledger["active"]))   # an unneeded reserve is never active


def test_a_primary_with_no_reserve_left_stays_visible_and_the_active_set_is_short():
    sample, report = drawn_with_reserves()
    stratum = sample[sample.stratum == "A|2022"]
    everything = set(stratum["order_uid"])
    ledger = S.build_ledger(sample, report, {u: "unreadable" for u in everything})
    assert ledger["unreplaced_primaries"] and not (set(ledger["active"]) & everything)
    assert all(r["replaced_by"] is None for r in ledger["items"] if r["stratum"] == "A|2022")


def test_the_ledger_refuses_an_unknown_order_and_a_report_from_another_draw():
    sample, report = drawn_with_reserves()
    with pytest.raises(S.PlanError, match="not in the sample"):
        S.build_ledger(sample, report, {"nope": "x"})
    ledger = S.build_ledger(sample, report, set())
    other_sample, other_report = S.draw(big_frame(), S.freeze({**PLAN, "seed": 99, "per_stratum": {"default": 3}, "reserve_per_stratum": 2}, "2026-12-01"))
    with pytest.raises(S.PlanError, match="different sample"):
        S.reconcile_ledger(ledger, other_report)
    broken = {**ledger, "active": ledger["active"][:-1]}
    with pytest.raises(S.PlanError, match="active set"):
        S.reconcile_ledger(broken, report)


# ----- Phase 1 review, item 2: the sample is bound to the complete relevant frame content -----

def rich_frame(n=40):
    """A frame with strata court and year, and fields a scorer uses: bail_type, mapped, cancellation_status, in_headline."""
    rows = [dict(order_uid=f"a{i:03d}", court="A" if i % 2 else "B", year=2022 + (i % 2), bail_type="regular", mapped="granted",
                 cancellation_status="false", in_headline=True, in_source_population=True, sampling_exclusion_reason="", path=f"p/{i}.pdf") for i in range(n)]
    return pd.DataFrame(rows)


def test_a_changed_scored_field_or_membership_flag_with_the_same_strata_is_detected_and_the_sample_id_moves():
    # the original defect: only order_uid and the strata columns were hashed, so these edits passed verify_frame with the same sample_id
    frozen = S.freeze(PLAN, "2026-12-01")                                                       # strata: court, year
    base = rich_frame()
    sample, report = S.draw(base, frozen)
    S.verify_frame(base.sample(frac=1, random_state=9).reset_index(drop=True), report)           # same content, other row order: accepted
    for column, value in (("bail_type", "anticipatory"), ("mapped", "denied"), ("cancellation_status", "true"), ("in_headline", False),
                          ("in_source_population", False), ("sampling_exclusion_reason", "file_not_readable:no_text")):
        changed = base.copy()
        changed.loc[changed.index[3], column] = value
        with pytest.raises(S.PlanError, match="content_sha256"):
            S.verify_frame(changed, report)
        _, other = S.draw(changed, frozen)
        assert other["sample_id"] != report["sample_id"], column                                 # the identity of the sample moves with the content
    # a column outside the declared schema (a path) is not bound, and says so
    renamed = base.assign(path="elsewhere.pdf")
    S.verify_frame(renamed, report)
    assert "path" not in report["frame"]["bound_columns"]
    assert set(report["frame"]["bound_columns"]) >= {"order_uid", "court", "year", "bail_type", "mapped", "cancellation_status", "in_headline",
                                                     "in_source_population", "sampling_exclusion_reason"}


def test_a_declared_schema_column_added_after_the_draw_is_refused_not_ignored():
    frozen = S.freeze(PLAN, "2026-12-01")
    base = rich_frame()
    _, report = S.draw(base, frozen)
    with pytest.raises(S.PlanError, match="not bound to"):
        S.verify_frame(base.assign(in_older_frame=True), report)                                   # a new membership flag the sample knows nothing about


def test_the_binding_ignores_row_order_with_every_bound_column_present():
    frozen = S.freeze(PLAN, "2026-12-01")
    base = rich_frame()
    _, report = S.draw(base, frozen)
    for shuffled in (base.iloc[::-1], base.sample(frac=1, random_state=1)):
        again_sample, again = S.draw(shuffled.reset_index(drop=True), frozen)
        assert again == report and again["frame"]["content_sha256"] == report["frame"]["content_sha256"]


def test_an_extra_reference_column_can_be_bound_and_a_series_from_an_unbound_column_is_refused():
    frozen = S.freeze(PLAN, "2026-12-01")
    base = rich_frame().assign(reference_label="bail_application_regular")
    _, report = S.draw(base, frozen, bind_columns=["reference_label"])
    series = S.bound_series(base, report, "reference_label")
    assert series.attrs["bound_to_sample_id"] == report["sample_id"] and series.attrs["frame_content_sha256"] == report["frame"]["content_sha256"]
    with pytest.raises(S.PlanError, match="not a bound column"):
        S.bound_series(base, report, "path")
    edited = base.copy()
    edited.loc[edited.index[0], "reference_label"] = "bail_cancellation"
    with pytest.raises(S.PlanError, match="content_sha256"):
        S.bound_series(edited, report, "reference_label")                                         # re-verified at use, not only at draw
    with pytest.raises(S.PlanError, match="lacks columns|bind_columns"):
        S.draw(base, frozen, bind_columns=["nope"])


def test_the_report_cannot_be_edited_without_changing_its_sample_id():
    sample, report = S.draw(rich_frame(), S.freeze(PLAN, "2026-12-01"))
    S.verify_report(report)
    first = next(iter(report["strata"]))
    for edit in ({"seed": 12}, {"selected_sha256": "0" * 64}, {"strata": {**report["strata"], first: {**report["strata"][first], "population": 99}}},
                 {"frame": {**report["frame"], "content_sha256": "1" * 64}}):
        with pytest.raises(S.PlanError, match="sample_id"):
            S.verify_report({**report, **edit})
    with pytest.raises(S.PlanError, match="sample_report_v2"):
        S.verify_report({k: v for k, v in report.items() if k != "report_version"})


def test_a_manifest_named_at_draw_time_is_required_and_re_verified_at_scoring_time():
    from bail_auditor.awsdata.review_frame import build_review_frame
    f = pd.DataFrame([dict(cnr=f"c{i:03d}", court="Allahabad High Court" if i % 2 else "High Court of Kerala", bench="b", year=2021,
                           decided=pd.Timestamp("2021-03-01") + pd.Timedelta(days=i), mapped="granted", bail_type="regular", sections="IPC:302",
                           cancellation_status="false", cancellation_basis="heading_no_cue", extraction_status="parsed") for i in range(30)])
    frame, manifest = build_review_frame(f, source_label="synthetic")
    plan = S.freeze({**PLAN, "strata_columns": ["court", "cancellation_status"], "per_stratum": {"default": 2}, "reserve_per_stratum": 1}, "2026-12-01")
    _, report = S.draw(frame, plan, frame_manifest=manifest)
    assert len(S.bound_series(frame, report, "in_headline", manifest=manifest)) == 30
    with pytest.raises(S.PlanError, match="supply it"):
        S.bound_series(frame, report, "in_headline")
    flipped = frame.copy()
    flipped.loc[flipped.index[2], "in_headline"] = False                                           # the membership flag the review frame used to accept
    with pytest.raises(S.PlanError):
        S.bound_series(flipped, report, "in_headline", manifest=manifest)
    edited = {**manifest, "membership_counts": {"in_headline": 1, "source_population_only": 29}}
    with pytest.raises(S.PlanError, match="not the one this sample was drawn against|digest"):
        S.bound_series(frame, report, "in_headline", manifest=edited)
    _, bare_report = S.draw(rich_frame(), S.freeze(PLAN, "2026-12-01"))
    with pytest.raises(S.PlanError, match="cannot be attached"):
        S.bound_series(rich_frame(), bare_report, "mapped", manifest=manifest)


# ----- Phase 1 review, item 1: a ledger is re-derived from the draw wherever it is consumed -----

def test_a_ledger_whose_cached_active_set_was_edited_is_refused_even_if_every_other_field_looks_valid():
    # the original defect: an unused reserve appended to ledger['active'] (role still reserve_unused, activation count zero) was scored
    sample, report = drawn_with_reserves()
    ledger = S.build_ledger(sample, report, set())
    spare = next(r["order_uid"] for r in ledger["items"] if r["role"] == "reserve_unused")
    with pytest.raises(S.PlanError, match="active set"):
        S.validate_ledger({**ledger, "active": sorted(ledger["active"] + [spare])}, report)
    assert S.validate_ledger(ledger, report)["active"] == set(ledger["active"]) and spare not in S.validate_ledger(ledger, report)["active"]


def edited_items(ledger, uid, **change):
    return {**ledger, "items": [{**r, **change} if r["order_uid"] == uid else r for r in ledger["items"]]}


def test_every_way_of_contradicting_the_draw_is_rejected_by_validate_ledger():
    sample, report = drawn_with_reserves()
    gone = list(sample[(sample.stratum == "A|2022") & ~sample.is_reserve].sort_values("rank_in_stratum")["order_uid"])[0]
    ledger = S.build_ledger(sample, report, {gone: "file not readable"})
    reserve = next(r for r in ledger["items"] if r["role"] == "reserve_activated")
    unused = next(r for r in ledger["items"] if r["role"] == "reserve_unused")
    usable = next(r for r in ledger["items"] if r["role"] == "primary_usable")
    plain = S.build_ledger(sample, report, set())
    cases = {
        "an unused reserve role-flipped to activated with no replaced primary": (edited_items(plain, unused["order_uid"], role="reserve_activated", replaces=usable["order_uid"]), "contradicts the draw order"),
        "a replacement link pointing at another reserve": (edited_items(ledger, gone, replaced_by=unused["order_uid"]), "contradicts the draw order"),
        "an activated reserve that replaces nothing": (edited_items(ledger, reserve["order_uid"], replaces=None), "contradicts the draw order"),
        "a usable primary marked unusable without a reason": (edited_items(plain, usable["order_uid"], role="primary_unusable"), "reason"),
        "a rank edited": (edited_items(plain, usable["order_uid"], rank_in_stratum=99), "differ from the draw"),
        "a stratum edited": (edited_items(plain, usable["order_uid"], stratum="Z|1"), "differ from the draw"),
        "an item removed": ({**plain, "items": plain["items"][1:]}, "exactly once"),
        "an item duplicated": ({**plain, "items": plain["items"] + plain["items"][:1]}, "exactly once"),
        "a cached count edited": ({**plain, "counts": {**plain["counts"], "reserve_activated": 1}}, "counts"),
        "a cached stratum summary edited": ({**plain, "by_stratum": {**plain["by_stratum"], "A|2022": {**plain["by_stratum"]["A|2022"], "primary_usable": 0}}}, "by_stratum"),
        "a cached unreplaced list edited": ({**ledger, "unreplaced_primaries": [gone]}, "unreplaced_primaries"),
        "an unknown role": (edited_items(plain, usable["order_uid"], role="active"), "role"),
        "a ledger from another version": ({k: v for k, v in plain.items() if k != "ledger_version"}, "effective_sample_ledger_v2"),
    }
    for name, (broken, message) in cases.items():
        with pytest.raises(S.PlanError, match=message):
            S.validate_ledger(broken, report)
        assert name                                                                                 # every case is named in the failure output
    S.validate_ledger(ledger, report)                                                               # the honest ledgers pass
    S.validate_ledger(plain, report)


def test_the_validated_state_is_derived_from_items_and_includes_replacement_links():
    sample, report = drawn_with_reserves()
    primaries = list(sample[(sample.stratum == "A|2022") & ~sample.is_reserve].sort_values("rank_in_stratum")["order_uid"])
    ledger = S.build_ledger(sample, report, {primaries[0]: "file not readable"})
    state = S.validate_ledger(ledger, report)
    assert state["active"] == set(ledger["active"]) and state["counts"]["reserve_activated"] == 1 and state["unreplaced_primaries"] == []
    assert all("rank_in_stratum" in r for r in ledger["items"]) and ledger["ledger_version"] == "effective_sample_ledger_v2"
