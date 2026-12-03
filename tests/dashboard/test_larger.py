import json

import pytest

from bail_auditor.dashboard import bundle as B
from bail_auditor.dashboard.larger import LargerError, build_larger_view

STANDARDIZED = {
    "table": [
        {"court": "Alpha", "n": 1000, "n_in_support": 800, "crude_rate": 0.90, "adjusted_rate": 0.93, "ci_low": 0.91, "ci_high": 0.95},
        {"court": "Beta", "n": 600, "n_in_support": 270, "crude_rate": 0.55, "adjusted_rate": 0.60, "ci_low": 0.55, "ci_high": 0.65},
    ],
    "support": {"strata_total": 22, "strata_used": 10, "reference_weights": {"Murder|Regular": 1.0}},
    "spread": {"point": 0.33, "ci_low": 0.28, "ci_high": 0.38},
    "settings": {"min_cell": 5, "n_boot": 2000, "seed": 7},
    "n_eligible": 1600,
    "caveats": ["Post-hoc and descriptive."],
}
LADDER = {
    "n": {"train": 700, "val": 150, "test": 150}, "test_grant_rate": 0.76, "bar_met": True,
    "models": {
        "A_court_only": {"macro_f1": 0.43, "brier": 0.169, "ece": 0.001, "accuracy": 0.76},
        "B_structured": {"macro_f1": 0.54, "brier": 0.165, "ece": 0.010, "accuracy": 0.77},
        "C_text_plus_structured": {"macro_f1": 0.81, "brier": 0.091, "ece": 0.020, "accuracy": 0.87},
        "T_tail_control": {"macro_f1": 0.98, "brier": 0.009, "ece": 0.008, "accuracy": 0.99},
    },
    "c_minus_b": {"macro_f1": {"difference": 0.27, "ci_low": 0.26, "ci_high": 0.29}, "brier": {"difference": -0.07, "ci_low": -0.08, "ci_high": -0.07}},
    "top_terms": {"granted": ["SECRETNAME", "allowed"], "denied": ["rejected"]},
    "settings": {"seed": 7, "n_boot": 1000},
}


def write(tmp_path, standardized=STANDARDIZED, ladder=LADDER):
    s, l = tmp_path / "standardized.json", tmp_path / "ladder_v2.json"
    s.write_text(json.dumps(standardized), encoding="utf-8")
    l.write_text(json.dumps(ladder), encoding="utf-8")
    return s, l


def test_view_sorts_courts_by_adjusted_rate_and_computes_coverage(tmp_path):
    view = build_larger_view(*write(tmp_path))
    assert [c["name"] for c in view["courts"]] == ["Alpha", "Beta"]
    beta = view["courts"][1]
    assert beta["share_in_support"] == pytest.approx(0.45) and beta["ci_low"] < beta["adjusted_rate"] < beta["ci_high"]
    assert view["spread"] == {"point": 0.33, "ci_low": 0.28, "ci_high": 0.38}
    assert (view["support"]["used"], view["support"]["total"], view["n_eligible"]) == (10, 22, 1600)


def test_ladder_is_summarised_with_a_fixed_invalidity_note_and_no_terms(tmp_path):
    view = build_larger_view(*write(tmp_path))
    keys = [m["key"] for m in view["ladder"]["models"]]
    assert keys == ["A_court_only", "B_structured", "C_text_plus_structured", "T_tail_control"]
    assert view["ladder"]["numerical_gate"] is True and view["ladder"]["claim_allowed"] is False and "bar_met" not in view["ladder"]
    assert "SECRETNAME" not in json.dumps(view) and "top_terms" not in json.dumps(view)


@pytest.mark.parametrize("mutate", [
    lambda s, l: s["table"][0].pop("adjusted_rate"),
    lambda s, l: s["table"][0].update(adjusted_rate=1.4),
    lambda s, l: s["table"][0].update(n_in_support=2000),
    lambda s, l: l["models"].pop("T_tail_control"),
])
def test_malformed_inputs_are_refused(tmp_path, mutate):
    s, l = json.loads(json.dumps(STANDARDIZED)), json.loads(json.dumps(LADDER))
    mutate(s, l)
    with pytest.raises(LargerError):
        build_larger_view(*write(tmp_path, s, l))


def test_bundle_carries_the_section_and_its_source_hashes_only_when_given(inputs, tmp_path):
    plain = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"])
    assert plain["larger"] is None
    s, l = write(tmp_path)
    full = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"], larger=(s, l))
    assert full["larger"]["courts"][0]["name"] == "Alpha"
    assert {"larger/standardized.json", "larger/ladder_v2.json"} <= set(full["meta"]["sources"])
    assert "SECRETNAME" not in B._dump(full).decode("utf-8")


CLUSTERED = json.loads(json.dumps(STANDARDIZED))
for _row, (_lo, _hi) in zip(CLUSTERED["table"], ((0.88, 0.96), (0.52, 0.68))):
    _row.update(cluster_ci_low=_lo, cluster_ci_high=_hi)
CLUSTERED["cluster"] = {"spread": {"ci_low": 0.20, "ci_high": 0.42}, "n_clusters": {"Alpha": 6, "Beta": 5}, "settings": {"cluster": "decision_year"}}
STRICT = json.loads(json.dumps(CLUSTERED))
STRICT["table"][1].update(adjusted_rate=0.64, ci_low=0.60, ci_high=0.68, cluster_ci_low=0.55, cluster_ci_high=0.72)
STRICT["spread"] = {"point": 0.29, "ci_low": 0.24, "ci_high": 0.34}


def test_year_resampled_intervals_and_the_model_validated_wording_are_carried(tmp_path):
    view = build_larger_view(*write(tmp_path, CLUSTERED))
    beta = view["courts"][1]
    assert (beta["cluster_ci_low"], beta["cluster_ci_high"]) == (0.52, 0.68)
    assert view["cluster"] == {"ci_low": 0.20, "ci_high": 0.42, "min_clusters": 5}
    assert "model" in view["label"].lower() and "no human" in view["label"].lower()


def test_the_label_names_four_courts_and_the_jharkhand_wording_rule_and_the_wider_card_explains_the_difference():
    from bail_auditor.dashboard import larger as L

    assert "four courts" in L.LABEL.lower() and "three courts" not in L.LABEL.lower()
    assert "rule-recovered" in L.LABEL and "\"Bail\"" in L.LABEL and "no human has read" in L.LABEL.lower()
    assert "Jharkhand" in L.WIDER_LABEL and "only recorded outcomes are used" in L.WIDER_LABEL


def test_without_cluster_fields_the_view_still_builds_and_says_so(tmp_path):
    view = build_larger_view(*write(tmp_path))
    assert view["cluster"] is None and "cluster_ci_low" not in view["courts"][0]


def test_a_second_run_is_summarised_as_a_sensitivity_check(tmp_path):
    s, l = write(tmp_path, CLUSTERED)
    strict = tmp_path / "strict.json"
    strict.write_text(json.dumps(STRICT), encoding="utf-8")
    view = build_larger_view(s, l, strict)
    sens = view["sensitivity"]
    assert [c["name"] for c in sens["courts"]] == ["Alpha", "Beta"] and sens["spread"]["point"] == 0.29
    assert sens["courts"][1]["adjusted_rate"] == 0.64 and (sens["support"]["used"], sens["support"]["total"]) == (10, 22)
    assert build_larger_view(s, l)["sensitivity"] is None


@pytest.mark.parametrize("mutate", [
    lambda s: s["table"][0].update(cluster_ci_low=0.97),                      # above the adjusted rate
    lambda s: s["table"][0].update(cluster_ci_high=1.3),
    lambda s: s["cluster"]["spread"].update(ci_low=0.5, ci_high=0.4),
    lambda s: s["table"][0].pop("cluster_ci_low"),                            # cluster block present, a court row lacks it
])
def test_malformed_cluster_fields_are_refused(tmp_path, mutate):
    bad = json.loads(json.dumps(CLUSTERED))
    mutate(bad)
    with pytest.raises(LargerError):
        build_larger_view(*write(tmp_path, bad))


def test_bundle_hashes_the_sensitivity_file_when_given(inputs, tmp_path):
    s, l = write(tmp_path, CLUSTERED)
    strict = tmp_path / "strict.json"
    strict.write_text(json.dumps(STRICT), encoding="utf-8")
    full = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"], larger=(s, l, strict))
    assert "larger/sensitivity.json" in full["meta"]["sources"] and full["larger"]["sensitivity"]["spread"]["point"] == 0.29


WIDER = json.loads(json.dumps(CLUSTERED))
WIDER["table"].append({"court": "Gamma", "n": 900, "n_in_support": 500, "crude_rate": 0.55, "adjusted_rate": 0.58, "ci_low": 0.54, "ci_high": 0.62,
                       "cluster_ci_low": 0.50, "cluster_ci_high": 0.66})
for _row, _share in zip(WIDER["table"], (0.83, 0.14, 0.44)):
    _row["labelled_share"] = _share
WIDER["spread"] = {"point": 0.35, "ci_low": 0.30, "ci_high": 0.40}
WIDER["n_eligible"] = 2500


def test_labelled_share_is_carried_per_court_and_checked(tmp_path):
    view = build_larger_view(*write(tmp_path, WIDER))
    assert {c["name"]: c["labelled_share"] for c in view["courts"]} == {"Alpha": 0.83, "Beta": 0.14, "Gamma": 0.44}
    bad = json.loads(json.dumps(WIDER))
    bad["table"][0]["labelled_share"] = 1.4
    with pytest.raises(LargerError):
        build_larger_view(*write(tmp_path, bad))


def test_a_wider_run_is_shown_with_a_fixed_not_comparable_warning_and_the_smallest_share(tmp_path):
    s, l = write(tmp_path, CLUSTERED)
    wider = tmp_path / "wider.json"
    wider.write_text(json.dumps(WIDER), encoding="utf-8")
    view = build_larger_view(s, l, None, wider)
    w = view["wider"]
    assert [c["name"] for c in w["courts"]] == ["Alpha", "Beta", "Gamma"]
    assert w["spread"]["point"] == 0.35 and w["n_eligible"] == 2500 and w["min_labelled_share"] == 0.14
    assert "not comparable" in w["label"].lower() and "do not read the gap" in w["label"].lower()
    assert build_larger_view(s, l)["wider"] is None


def test_bundle_hashes_the_wider_file_when_given(inputs, tmp_path):
    s, l = write(tmp_path, CLUSTERED)
    wider = tmp_path / "wider.json"
    wider.write_text(json.dumps(WIDER), encoding="utf-8")
    full = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"], larger=(s, l, None, wider))
    assert "larger/wider.json" in full["meta"]["sources"] and full["larger"]["wider"]["courts"][0]["name"] == "Alpha"
    assert "larger/sensitivity.json" not in full["meta"]["sources"]


def _court_selection(recorded, unrecorded, decided, labelled, corrected, lo, hi, n=60):
    return {"labelled_only_rate": labelled, "corrected_rate": corrected, "ci_low": lo, "ci_high": hi,
            "decided_share_of_unrecorded": decided, "n_sample": n, "second_reader": {"n": 20, "agree": 19},
            "sample": {"granted": 30, "denied": 10, "unclear": 20},
            "totals": {"granted": recorded - 10, "denied": 10, "unrecorded": unrecorded},
            "by_wording": {"SECRET WORDING": {"granted": 3}}}


SELECTION = {
    "courts": {
        "Alpha": _court_selection(1000, 200, 0.4, 0.90, 0.88, 0.86, 0.90),
        "Beta": _court_selection(300, 900, 0.8, 0.55, 0.70, 0.62, 0.77),
    },
    "overall": {"second_reader_n": 40, "second_reader_agree": 38, "second_reader_agreement": 0.95, "indicative_only": False},
}


def write_selection(tmp_path, doc=SELECTION):
    path = tmp_path / "selection.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def test_selection_check_keeps_aggregates_only_and_states_both_gaps(tmp_path):
    s, l = write(tmp_path, CLUSTERED)
    view = build_larger_view(s, l, None, None, write_selection(tmp_path))["selection"]
    assert [c["name"] for c in view["courts"]] == ["Alpha", "Beta"]                     # highest corrected rate first
    beta = view["courts"][1]
    assert (beta["recorded"], beta["unrecorded"], beta["n_sample"]) == (300, 900, 60)
    assert beta["decided_share"] == 0.8 and beta["labelled_only_rate"] == 0.55 and beta["corrected_rate"] == 0.70
    assert view["spread"] == {"labelled_only": pytest.approx(0.35), "corrected": pytest.approx(0.18)}
    assert view["second_reader"] == {"n": 40, "agree": 38} and view["indicative_only"] is False
    dump = json.dumps(view)
    assert "SECRET WORDING" not in dump and "by_wording" not in dump and "sample" not in view["courts"][0]
    assert "no human" in view["label"].lower() and "not adjusted for offense type" in view["label"].lower()


def test_without_a_selection_file_the_view_has_none(tmp_path):
    s, l = write(tmp_path, CLUSTERED)
    assert build_larger_view(s, l)["selection"] is None


def test_selection_check_below_the_agreement_bar_is_marked_indicative_only(tmp_path):
    weak = json.loads(json.dumps(SELECTION))
    weak["overall"].update(second_reader_agree=30, second_reader_agreement=0.75, indicative_only=True)
    s, l = write(tmp_path, CLUSTERED)
    assert build_larger_view(s, l, None, None, write_selection(tmp_path, weak))["selection"]["indicative_only"] is True


@pytest.mark.parametrize("mutate", [
    lambda d: d["courts"]["Alpha"].update(corrected_rate=0.95),                        # outside its own interval
    lambda d: d["courts"]["Alpha"].update(ci_high=1.2),
    lambda d: d["courts"]["Alpha"].update(decided_share_of_unrecorded=-0.1),
    lambda d: d["courts"]["Alpha"]["totals"].pop("unrecorded"),
    lambda d: d["overall"].pop("second_reader_n"),
    lambda d: d.update(courts={}),
])
def test_malformed_selection_files_are_refused(tmp_path, mutate):
    bad = json.loads(json.dumps(SELECTION))
    mutate(bad)
    s, l = write(tmp_path, CLUSTERED)
    with pytest.raises(LargerError):
        build_larger_view(s, l, None, None, write_selection(tmp_path, bad))


def test_bundle_hashes_the_selection_file_when_given(inputs, tmp_path):
    s, l = write(tmp_path, CLUSTERED)
    full = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"],
                          larger=(s, l, None, None, write_selection(tmp_path)))
    assert "larger/selection.json" in full["meta"]["sources"] and full["larger"]["selection"]["courts"][0]["name"] == "Alpha"
    assert "SECRET WORDING" not in B._dump(full).decode("utf-8")


def _pop_inputs(tmp_path, *, main_policy="cancellation_screened", unknown_policy="includes_unknown", unknown_n=1650, earlier_n=1700):
    std = {**STANDARDIZED, "population": {"policy": main_policy, "eligible": 1600, "excluded": {"bail_cancellation_case": 30, "bail_cancellation_unknown": 70},
                                         "unknown_status_in_frame": 70, "unknown_status_admitted": 0}}
    s, l = write(tmp_path, std)
    unknown = {**STANDARDIZED, "n_eligible": unknown_n, "spread": {"point": 0.31}, "population": {"policy": unknown_policy, "unknown_status_admitted": 50}}
    earlier = {**STANDARDIZED, "n_eligible": earlier_n, "spread": {"point": 0.34}}
    status = {"tables": {"features_v2_validated4_parser2_status1_ruleB.parquet": {"populations": {
        "cancellation_screened": {"by_court": {"Alpha": 1000, "Beta": 600}},
        "includes_unknown": {"by_court": {"Alpha": 1030, "Beta": 620}},
        "earlier_assumption_all_merits": {"by_court": {"Alpha": 1050, "Beta": 650}}}}}}
    paths = {}
    for name, doc in (("unknown", unknown), ("earlier", earlier), ("status", status)):
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps(doc), encoding="utf-8")
    return s, l, paths


def test_population_block_states_the_policy_the_three_readings_and_reconciles_counts(tmp_path):
    s, l, paths = _pop_inputs(tmp_path)
    pop = build_larger_view(s, l, population_paths=paths)["population"]
    assert pop["policy"] == "cancellation_screened" and pop["eligible"] == 1600
    assert [r["key"] for r in pop["readings"]] == ["earlier", "screened", "includes_unknown"]
    assert [r["n"] for r in pop["readings"]] == [1700, 1600, 1650] and pop["readings"][2]["unknown_admitted"] == 50
    assert pop["readings"][1]["gap_points"] == pytest.approx(33.0) and pop["by_court"][0] == {"name": "Alpha", "screened": 1000, "includes_unknown": 1030, "earlier": 1050}
    assert any("not verified merits-only" in text for text in pop["limits"])


@pytest.mark.parametrize("kw", [{"main_policy": "includes_unknown"}, {"unknown_policy": "cancellation_screened"}, {"unknown_n": 1700}, {"earlier_n": 1600}])
def test_population_refuses_wrong_policy_or_counts_that_do_not_reconcile(tmp_path, kw):
    s, l, paths = _pop_inputs(tmp_path, **kw)
    with pytest.raises(LargerError):
        build_larger_view(s, l, population_paths=paths)


def test_no_population_inputs_gives_no_block(tmp_path):
    assert build_larger_view(*write(tmp_path))["population"] is None
