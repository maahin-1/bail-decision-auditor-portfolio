import pandas as pd

from bail_auditor.awsdata.widesheet import find_row, wide_text


def _frame():
    return pd.DataFrame({
        "court": ["A", "A", "A", "B"],
        "tail": ["intro text one the application is allowed", "other order the application is allowed",
                 "third order, bail is rejected", "intro text one the application is allowed"],
    })


def test_a_sheet_ending_matches_the_row_whose_tail_ends_with_it():
    assert find_row("bail is rejected", _frame(), "A") == 2


def test_the_court_limits_the_match():
    assert find_row("bail is rejected", _frame(), "B") is None


def test_an_ambiguous_ending_gives_none():
    assert find_row("the application is allowed", _frame(), "A") is None


def test_whitespace_differences_do_not_matter():
    frame = pd.DataFrame({"court": ["A"], "tail": ["x   the\n application   is   allowed "]})
    assert find_row("the application is allowed", frame, "A") == 0


def test_wide_text_collapses_whitespace_and_keeps_the_last_characters():
    text = "a\n\n b  " * 1000
    out = wide_text(text, 3000)
    assert len(out) == 3000 and "\n" not in out and "  " not in out
    assert wide_text("short  text", 3000) == "short text"
    assert wide_text(None, 3000) == ""
