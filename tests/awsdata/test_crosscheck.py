import pytest

from bail_auditor.awsdata.crosscheck import agreement, operative_label


@pytest.mark.parametrize("tail,expected", [
    ("Heard counsel. The bail application is allowed. The applicant shall be released on bail on furnishing a bond.", "granted"),
    ("In the result, the application stands allowed. Let the applicant be enlarged on bail.", "granted"),
    ("Accordingly, bail is granted to the petitioner subject to the conditions below.", "granted"),
    ("The petitioner is directed to be released on bail on executing a bond of Rs.50,000.", "granted"),
    ("Considering the gravity of the offence, the bail application is rejected.", "denied"),
    ("I find no ground to grant bail. The application is dismissed.", "denied"),
    ("The petition stands dismissed.", "denied"),
    ("The learned counsel prayed for time. List on 12.03.2024.", None),
    ("The application is allowed in part but the prayer for release is rejected.", None),   # both signals: no call
    ("", None),
    (None, None),
])
def test_operative_label_reads_only_the_clear_cases(tail, expected):
    assert operative_label(tail) == expected


def test_only_the_end_of_the_order_counts():
    body = "The prosecution says the earlier application was rejected in 2019. " + "x " * 4000
    assert operative_label(body + "Bail is granted.") == "granted"


def test_agreement_counts_only_cases_the_rule_could_call_and_reports_coverage():
    rows = [
        ("A", "granted", "granted"), ("A", "granted", "denied"), ("A", "denied", "denied"),
        ("A", "denied", None), ("B", "granted", "granted"),
    ]
    out = agreement(rows)
    assert out["A"] == {"sampled": 4, "called": 3, "agree": 2, "agreement": 2 / 3, "coverage": 3 / 4}
    assert out["B"]["agreement"] == 1.0
