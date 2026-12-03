import copy

import pytest

from bail_auditor.dashboard import release as R
from test_similar import BASE, make, pad


def features(rows=BASE):
    return make(pad(rows))


def std_from(table):
    counted = R.recount(table)
    return {"n_eligible": counted["n_eligible"], "population": {"policy": "cancellation_screened", "eligible": counted["n_eligible"]},
            "table": [{"court": c, "n": n, "crude_rate": rate} for c, (n, rate) in counted["courts"].items()],
            "spread": {"point": 0.109}}


def gap_for(sha, n, main=10.9):
    return {"features_sha256": sha, "n_eligible": n, "population": {"policy": "cancellation_screened"}, "variants": [{"id": "1", "gap_points": main}, {"id": "2", "gap_points": 8.0}]}


def test_recount_gives_per_court_counts_and_rates():
    counted = R.recount(features())
    assert counted["n_eligible"] == 50 + 40 + 60 + 35 + 31            # every court is in BASE, so no filler
    assert counted["courts"]["Allahabad"] == (90, pytest.approx(70 / 90))


def test_reconcile_accepts_the_result_its_features_table_produced():
    table = features()
    assert R.reconcile(std_from(table), table, "main") == []


def test_reconcile_refuses_a_result_from_a_different_table():
    table = features()
    std = std_from(table)
    older = features(BASE + [("Kerala", "IPC:420", "regular", 5, 3, False)])       # the same courts, a different cohort
    problems = R.reconcile(std, older, "main")
    assert any("eligible orders" in p for p in problems) and any("Kerala" in p for p in problems)


def test_reconcile_refuses_a_changed_rate_even_when_counts_agree():
    table = features()
    std = std_from(table)
    std["table"][0]["crude_rate"] += 0.01
    assert any("crude rate" in p for p in R.reconcile(std, table, "main"))


def test_reconcile_refuses_different_courts():
    table = features()
    std = std_from(table)
    std["table"] = std["table"][:-1]
    assert any("courts differ" in p for p in R.reconcile(std, table, "main"))


def test_gap_lineage_accepts_a_run_on_this_table_with_the_same_main_gap():
    std = {"n_eligible": 100, "spread": {"point": 0.109}, "population": {"policy": "cancellation_screened"}}
    assert R.check_gap_lineage(gap_for("abc", 100), std, "abc") == []


def test_gap_lineage_refuses_an_old_sensitivity_file_that_names_no_features_hash():
    std = {"n_eligible": 100, "spread": {"point": 0.109}, "population": {"policy": "cancellation_screened"}}
    old = {"features": "features_v2_validated4_ruleB.parquet", "n_eligible": 100, "variants": [{"id": "1", "gap_points": 10.9}]}
    assert any("features_sha256" in p for p in R.check_gap_lineage(old, std, "abc"))


def test_gap_lineage_refuses_a_different_table_count_or_main_gap():
    std = {"n_eligible": 100, "spread": {"point": 0.109}, "population": {"policy": "cancellation_screened"}}
    assert any("eligible orders" in p for p in R.check_gap_lineage(gap_for("abc", 90), std, "abc"))
    assert any("main gap" in p for p in R.check_gap_lineage(gap_for("abc", 100, main=12.1), std, "abc"))
    assert any("different" in p or "features_sha256" in p for p in R.check_gap_lineage(gap_for("zzz", 100), std, "abc"))


def with_old(table, sections=None):
    out = table.copy()
    out["sections_old"] = out["sections"]
    if sections is not None:
        out["sections"] = sections
    return out


def test_orders_lineage_accepts_the_reread_table_that_matches_the_comparison():
    table = features()
    assert R.check_orders_lineage(with_old(table), table) == []


def test_orders_lineage_refuses_a_table_that_was_never_reread():
    table = features()
    assert any("sections_old" in p for p in R.check_orders_lineage(table, table))


def test_orders_lineage_refuses_different_sections_for_the_same_orders():
    table = features()
    changed = with_old(table, sections="IPC:999")
    assert any("different offence sections" in p for p in R.check_orders_lineage(changed, table))


def test_orders_lineage_refuses_a_table_sharing_no_order_with_the_comparison():
    table = features()
    other = with_old(table).assign(cnr=lambda d: "Z" + d["cnr"])
    assert any("no order in common" in p for p in R.check_orders_lineage(other, table))


def test_release_id_is_stable_order_independent_and_sensitive_to_every_input():
    a = {"larger/standardized.json": "1", "similar/features_b": "2"}
    assert R.release_id(a) == R.release_id(dict(reversed(list(a.items()))))
    changed = copy.deepcopy(a)
    changed["similar/features_b"] = "3"
    assert R.release_id(a) != R.release_id(changed) and len(R.release_id(a)) == 16


def test_missing_inputs_names_each_absent_required_file(tmp_path):
    here = tmp_path / "here.json"
    here.write_text("{}")
    assert R.missing_inputs({"a": here, "b": tmp_path / "gone.json"}) == [f"b ({tmp_path / 'gone.json'})"]
