import pandas as pd
import pytest

from bail_auditor.awsdata.handcheck import draw_sample, make_files, score_sheets


def _table(n_per=80):
    rows = []
    for court in ("Alpha", "Beta"):
        for label in (0, 1):
            rows += [dict(court=court, label=label, tail=f"order end {court} {label} number {i} " * 3) for i in range(n_per)]
    return pd.DataFrame(rows)


def test_sample_is_stratified_by_court_and_class_and_reproducible():
    a, b = draw_sample(_table(), per_class=60, seed=5), draw_sample(_table(), per_class=60, seed=5)
    assert a.equals(b)
    assert a.groupby(["court", "label"]).size().eq(60).all() and len(a) == 240


def test_a_small_court_class_gives_all_it_has():
    small = _table(20)
    assert draw_sample(small, per_class=60, seed=1).groupby(["court", "label"]).size().eq(20).all()


def test_sheet_hides_the_mapped_label_and_the_key_holds_it(tmp_path):
    sample = draw_sample(_table(), per_class=10, seed=2)
    files = make_files(sample, tmp_path, chars=200)
    sheet = pd.read_csv(files["Alpha"]["sheet"], keep_default_na=False, encoding="utf-8-sig")
    key = pd.read_csv(files["Alpha"]["key"], keep_default_na=False, encoding="utf-8-sig")
    assert list(sheet.columns) == ["item_id", "order_end", "human_label"]
    assert (sheet["human_label"] == "").all() and len(sheet) == 20
    assert not {"label", "mapped", "court"} & set(sheet.columns)
    assert set(key["mapped"]) == {"granted", "denied"} and set(key["item_id"]) == set(sheet["item_id"])
    assert sheet["order_end"].str.len().le(200).all()
    # classes are interleaved, not listed in blocks
    mapped_in_sheet_order = key.set_index("item_id").loc[sheet["item_id"], "mapped"].tolist()
    assert mapped_in_sheet_order != sorted(mapped_in_sheet_order)


def _answered(files, court, wrong=0, unclear=0, blank=0):
    sheet = pd.read_csv(files[court]["sheet"], keep_default_na=False, encoding="utf-8-sig")
    key = pd.read_csv(files[court]["key"], keep_default_na=False, encoding="utf-8-sig").set_index("item_id")
    sheet["human_label"] = key.loc[sheet["item_id"], "mapped"].to_numpy()
    flip = {"granted": "denied", "denied": "granted"}
    for i in range(wrong):
        sheet.loc[i, "human_label"] = flip[sheet.loc[i, "human_label"]]
    for i in range(wrong, wrong + unclear):
        sheet.loc[i, "human_label"] = "unclear"
    for i in range(wrong + unclear, wrong + unclear + blank):
        sheet.loc[i, "human_label"] = ""
    sheet.to_csv(files[court]["sheet"], index=False)


def test_scoring_applies_the_frozen_bars_per_court_class_and_overall(tmp_path):
    files = make_files(draw_sample(_table(), per_class=60, seed=3), tmp_path)
    _answered(files, "Alpha")                      # everything agrees
    _answered(files, "Beta", wrong=20)             # 20 of 120 wrong
    out = score_sheets(files)
    alpha, beta = out["courts"]["Alpha"], out["courts"]["Beta"]
    assert alpha["status"] == "pass" and alpha["accuracy"] == 1.0
    assert beta["status"] == "fail" and beta["wrong"] == 20
    assert out["overall"]["n"] == 240 and out["overall"]["accuracy"] == pytest.approx(220 / 240)
    assert out["overall"]["wilson_low"] < out["overall"]["accuracy"]


def test_unclear_counts_against_the_label_and_blank_means_the_sheet_is_incomplete(tmp_path):
    files = make_files(draw_sample(_table(), per_class=60, seed=4), tmp_path)
    _answered(files, "Alpha", unclear=15)
    _answered(files, "Beta", blank=3)
    out = score_sheets(files)
    assert out["courts"]["Alpha"]["unclear"] == 15 and out["courts"]["Alpha"]["status"] == "fail"
    assert out["courts"]["Beta"]["status"] == "incomplete" and out["courts"]["Beta"]["blank"] == 3


def test_a_court_passes_only_if_each_class_reaches_the_bar(tmp_path):
    files = make_files(draw_sample(_table(), per_class=60, seed=6), tmp_path)
    sheet = pd.read_csv(files["Alpha"]["sheet"], keep_default_na=False, encoding="utf-8-sig")
    key = pd.read_csv(files["Alpha"]["key"], keep_default_na=False, encoding="utf-8-sig").set_index("item_id")
    sheet["human_label"] = key.loc[sheet["item_id"], "mapped"].to_numpy()
    denied = sheet[key.loc[sheet["item_id"], "mapped"].to_numpy() == "denied"].index[:10]   # 10 of 60 denied wrong: 83% < 90%
    sheet.loc[denied, "human_label"] = "granted"
    sheet.to_csv(files["Alpha"]["sheet"], index=False)
    _answered(files, "Beta")
    out = score_sheets(files)["courts"]["Alpha"]
    assert out["classes"]["denied"]["accuracy"] == pytest.approx(50 / 60) and out["classes"]["granted"]["accuracy"] == 1.0
    assert out["accuracy"] > 0.9 and out["status"] == "fail"     # overall is above 90% but one class is not


def test_a_truncated_sheet_is_incomplete_not_a_pass(tmp_path):
    files = make_files(draw_sample(_table(), per_class=60, seed=8), tmp_path)
    _answered(files, "Alpha")
    _answered(files, "Beta")
    sheet = pd.read_csv(files["Alpha"]["sheet"], keep_default_na=False, encoding="utf-8-sig")
    sheet.head(2).to_csv(files["Alpha"]["sheet"], index=False)       # 118 of 120 items dropped
    out = score_sheets(files)["courts"]["Alpha"]
    assert out["status"] == "incomplete" and out["missing"] == 118


def test_an_answer_for_an_item_that_is_not_in_the_key_is_refused(tmp_path):
    files = make_files(draw_sample(_table(), per_class=60, seed=9), tmp_path)
    _answered(files, "Alpha")
    _answered(files, "Beta")
    sheet = pd.read_csv(files["Alpha"]["sheet"], keep_default_na=False, encoding="utf-8-sig")
    sheet.loc[0, "item_id"] = "not-in-key"
    sheet.to_csv(files["Alpha"]["sheet"], index=False)
    with pytest.raises(ValueError):
        score_sheets(files)
