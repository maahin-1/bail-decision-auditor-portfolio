from bail_auditor.dashboard.disclosure import MIN_CELL_SCOPE, check_disclosure, disclosure_report
from bail_auditor.dashboard.similar import check_similar
from test_similar import view


def orders_doc(counts):
    """counts: {(court index, category index, bail index): number of rows}"""
    rows = []
    for (c, g, b), n in counts.items():
        rows += [[c, g, b, 0, 2022, 5, "302", "data/pdf/year=2022/court=1_1/bench=x/a.pdf"] for _ in range(n)]
    return {"min_cell": 5, "rows": rows,
            "dicts": {"courts": ["Allahabad", "Kerala", "Bombay"], "categories": ["Murder", "Fraud or Cheating"], "bail_types": ["Regular", "Anticipatory"], "outcomes": ["granted", "denied"]}}


def test_the_similar_section_carries_the_scope_statement_and_the_check_requires_it():
    doc = view()
    assert doc["scope"] == MIN_CELL_SCOPE
    assert "display rule" in doc["scope"] and "not a confidentiality guarantee" in doc["scope"]
    assert check_similar(doc) == []
    doc["scope"] = "No small group can be recovered."
    assert any("display rule" in p for p in check_similar(doc))
    del doc["scope"]
    assert any("display rule" in p for p in check_similar(doc))


def test_the_report_counts_groups_the_orders_file_lists_but_similar_withholds():
    bundle = {"similar": view()}
    # Allahabad Murder Regular is published by Similar (50 orders); Kerala Murder Regular (12 orders here) is withheld there.
    # Bombay is not one of the four courts the Similar page covers, so its group is not counted as withheld there.
    report = disclosure_report(bundle, orders_doc({(0, 0, 0): 50, (1, 0, 0): 12, (1, 1, 1): 3, (2, 0, 0): 4}))
    assert report["orders"]["groups"] == 4 and report["orders"]["groups_under_30"] == 3 and report["orders"]["groups_under_page_min"] == 2
    countable = report["countable_from_orders"]
    assert countable["groups_in_those_courts_that_similar_does_not_publish"] == 2 and countable["smallest_such_group"] == 3
    assert countable["of_which_under_30_orders"] == 2 and countable["courts_covered_by_similar"] == 4
    assert report["similar"]["scope_stated"] is True and report["similar"]["smallest_published"] >= 30
    assert check_disclosure(report) == []


def test_the_report_holds_aggregates_only():
    report = disclosure_report({"similar": view()}, orders_doc({(0, 0, 0): 50}))
    text = str(report)
    assert "a.pdf" not in text and "cnr" not in text.lower()


def test_the_check_refuses_a_released_cell_under_the_minimum_or_a_missing_statement():
    report = disclosure_report({"similar": view()}, None)
    assert check_disclosure(report) == []
    bad = dict(report, similar=dict(report["similar"], smallest_published=12))
    assert any("under the minimum" in p for p in check_disclosure(bad))
    unstated = dict(report, similar=dict(report["similar"], scope_stated=False))
    assert any("display rule" in p for p in check_disclosure(unstated))
