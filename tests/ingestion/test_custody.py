from bail_auditor.ingestion.custody import extract_custody_days


def test_stated_duration_in_years_words():
    assert extract_custody_days("The applicant has been in custody for nearly two years.") == 730


def test_stated_duration_spent_in_custody():
    assert extract_custody_days("He has spent 8 months in custody awaiting trial.") == 240


def test_stated_duration_in_days():
    assert extract_custody_days("The accused was in custody for 248 days.") == 248


def test_stated_duration_noun_form():
    assert extract_custody_days("Having undergone 5 years in custody, bail is warranted.") == 1825


def test_since_date_resolved_against_judgment_date():
    text = "The petitioner has been in custody since 04.09.2020."
    assert extract_custody_days(text, judgment_date="2021-08-11") == 341


def test_since_month_year_resolved_against_judgment_date():
    text = "The applicant has been in jail since May 2022."
    assert extract_custody_days(text, judgment_date="2024-12-12") == 956


def test_since_date_without_judgment_date_returns_none():
    assert extract_custody_days("He has been in custody since 04.09.2020.") is None


def test_since_date_after_judgment_date_returns_none():
    text = "in custody since 04.09.2023"
    assert extract_custody_days(text, judgment_date="2021-08-11") is None


def test_sentence_terms_are_not_custody_served():
    text = "He was convicted and sentenced to rigorous imprisonment for three years."
    assert extract_custody_days(text) is None


def test_no_duration_mentioned_returns_none():
    assert extract_custody_days("The court heard arguments on the bail application.") is None


def test_multiple_durations_take_the_longest():
    text = "He was in custody for 2 months earlier and in custody for 3 years in total."
    assert extract_custody_days(text) == 1095


def test_stated_duration_preferred_over_since_date():
    text = "He has been in custody for two years, in custody since 04.09.2020."
    assert extract_custody_days(text, judgment_date="2021-08-11") == 730


def test_implausible_since_date_is_ignored_not_fatal():
    # OCR can turn a year into 202 or 20221; the parser must skip it rather than overflow.
    text = "in custody since 03.01.0202 and in custody since 01.02.2024"
    assert extract_custody_days(text, "2024-06-01") == 121
    assert extract_custody_days("in custody since 03.01.0202", "2024-06-01") is None
