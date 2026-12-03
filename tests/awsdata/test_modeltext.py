from bail_auditor.awsdata.modeltext import HEAD_CHARS, TAIL_CHARS, windows


def test_head_is_masked_and_capped_and_tail_is_raw_and_capped():
    body = "The applicant is in jail since 2022. " * 100
    text = "Heard counsel. The bail application is allowed. " + body + " The applicant is released on bail on bond."
    head, tail = windows(text)
    assert len(head) <= HEAD_CHARS and len(tail) <= TAIL_CHARS
    assert "bail application is allowed" not in head.lower()        # outcome phrase masked
    assert "released on bail" in tail                               # tail is the unmasked leakage control
    assert head.startswith("Heard counsel.")


def test_whitespace_is_collapsed_and_short_text_is_kept_whole():
    head, tail = windows("Line one\n\n  line   two\t.")
    assert head == tail == "Line one line two ."


def test_missing_text_gives_empty_windows():
    assert windows(None) == ("", "") and windows("") == ("", "")
