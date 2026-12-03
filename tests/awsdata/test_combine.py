import pandas as pd
import pytest

from bail_auditor.awsdata.combine import combine, passed_courts


def _score(**statuses):
    return {"courts": {court: {"status": status} for court, status in statuses.items()}}


def test_only_courts_with_status_pass_are_taken():
    score = _score(**{"Orissa High Court": "pass", "Bombay High Court": "fail", "Gauhati High Court": "incomplete"})
    assert passed_courts(score) == ["Orissa High Court"]


def test_nothing_passes_gives_an_empty_list():
    assert passed_courts(_score(**{"Orissa High Court": "fail"})) == []
    assert passed_courts({"courts": {}}) == []


def _frame(court, n, tag="b"):
    return pd.DataFrame({"cnr": [f"{tag}-{court[:2]}{i}" for i in range(n)], "court": court, "mapped": "granted", "sections": "IPC:302"})


def test_combine_keeps_court_typed_rows_and_adds_recovered_only_for_passed_courts():
    base = pd.concat([_frame("Orissa High Court", 3), _frame("Bombay High Court", 2)])
    recovered = pd.concat([_frame("Orissa High Court", 4, "r"), _frame("Bombay High Court", 5, "r")])
    out = combine(base, recovered, ["Orissa High Court"])
    counts = out.groupby(["court", "label_source"]).size().to_dict()
    assert counts == {("Bombay High Court", "court_typed"): 2, ("Orissa High Court", "court_typed"): 3,
                      ("Orissa High Court", "recovered"): 4}


def test_combine_with_no_passed_court_returns_the_base_unchanged_but_tagged():
    base = _frame("Orissa High Court", 3)
    out = combine(base, _frame("Orissa High Court", 4, "r"), [])
    assert len(out) == 3 and set(out["label_source"]) == {"court_typed"}


def test_an_order_in_both_sources_is_counted_once_as_court_typed():
    base = _frame("Orissa High Court", 3)
    recovered = base.copy()
    out = combine(base, recovered, ["Orissa High Court"])
    assert len(out) == 3 and set(out["label_source"]) == {"court_typed"}


def test_recovered_rows_must_carry_a_label():
    bad = _frame("Orissa High Court", 2, "r").assign(mapped=["granted", None])
    with pytest.raises(ValueError):
        combine(_frame("Orissa High Court", 1), bad, ["Orissa High Court"])
