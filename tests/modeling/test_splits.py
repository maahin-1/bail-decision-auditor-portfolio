import pandas as pd
import pytest

from bail_auditor.modeling.prepare import build_model_frame
from bail_auditor.modeling.splits import make_splits


def _frame():
    rows = []
    for source in ("bail1200", "ildc"):
        for outcome in ("bail_granted", "bail_denied"):
            for i in range(40):
                rows.append((f"{source}-{outcome}-{i}", source, f"{source} {outcome} facts {i}", outcome))
    # three pairs of different cases with identical text
    for k in range(3):
        for dup in ("a", "b"):
            rows.append((f"dup-{k}-{dup}", "ildc", f"identical facts number {k}", "bail_granted"))
    df = pd.DataFrame(rows, columns=["case_id", "source_dataset", "fact_summary", "outcome"])
    return build_model_frame(df, mode="historical")


def test_splits_are_disjoint_and_cover_every_case():
    frame = _frame()
    splits = make_splits(frame, 0.15, 0.15, seed=1)
    ids = [set(splits[name]["case_id"]) for name in ("train", "val", "test")]
    assert ids[0].isdisjoint(ids[1]) and ids[0].isdisjoint(ids[2]) and ids[1].isdisjoint(ids[2])
    assert set().union(*ids) == set(frame["case_id"])


def test_cases_with_identical_text_land_in_the_same_split():
    splits = make_splits(_frame(), 0.15, 0.15, seed=1)
    combined = pd.concat(splits.values())
    for k in range(3):
        pair = combined[combined["case_id"].str.startswith(f"dup-{k}-")]
        assert pair["split"].nunique() == 1


def test_split_sizes_and_stratification_are_close_to_requested():
    frame = _frame()
    splits = make_splits(frame, 0.15, 0.15, seed=1)
    n = len(frame)
    assert 0.12 <= len(splits["test"]) / n <= 0.19
    assert 0.12 <= len(splits["val"]) / n <= 0.19
    for stratum in frame["stratum"].unique():
        assert (splits["train"]["stratum"] == stratum).sum() > 0
        assert (splits["test"]["stratum"] == stratum).sum() > 0


def test_splits_are_deterministic_and_seed_dependent():
    frame = _frame()
    a = make_splits(frame, 0.15, 0.15, seed=1)
    b = make_splits(frame, 0.15, 0.15, seed=1)
    c = make_splits(frame, 0.15, 0.15, seed=2)
    assert a["test"]["case_id"].tolist() == b["test"]["case_id"].tolist()
    assert a["test"]["case_id"].tolist() != c["test"]["case_id"].tolist()


def test_invalid_fractions_raise():
    with pytest.raises(ValueError):
        make_splits(_frame(), 0.6, 0.5, seed=1)
    with pytest.raises(ValueError):
        make_splits(_frame(), 0.0, 0.0, seed=1)


def _with_small_stratum(n_groups, source="smallsrc", outcome="bail_granted"):
    rows = []
    for source_, outcome_ in (("bail1200", "bail_granted"), ("bail1200", "bail_denied"),
                              ("ildc", "bail_granted"), ("ildc", "bail_denied")):
        for i in range(40):
            rows.append((f"{source_}-{outcome_}-{i}", source_, f"{source_} {outcome_} facts {i}", outcome_))
    for i in range(n_groups):
        rows.append((f"small-{i}", source, f"small stratum facts {i}", outcome))
    return build_model_frame(
        pd.DataFrame(rows, columns=["case_id", "source_dataset", "fact_summary", "outcome"]), mode="historical")


def _group_counts(splits, stratum):
    return {
        name: splits[name].loc[splits[name]["stratum"] == stratum, "group_id"].nunique()
        for name in ("train", "val", "test")
    }


def test_stratum_with_three_groups_is_in_every_split():
    frame = _with_small_stratum(3)
    counts = _group_counts(make_splits(frame, 0.15, 0.15, seed=1), "smallsrc|1")
    assert counts == {"train": 1, "val": 1, "test": 1}


def test_four_group_stratum_with_large_fractions_keeps_train_group():
    frame = _with_small_stratum(4)
    counts = _group_counts(make_splits(frame, 0.45, 0.45, seed=1), "smallsrc|1")
    assert counts["train"] >= 1 and counts["val"] >= 1 and counts["test"] >= 1
    assert sum(counts.values()) == 4


def test_stratum_with_two_groups_goes_to_train_and_warns(caplog):
    frame = _with_small_stratum(2)
    with caplog.at_level("WARNING"):
        splits = make_splits(frame, 0.15, 0.15, seed=1)
    counts = _group_counts(splits, "smallsrc|1")
    assert counts == {"train": 2, "val": 0, "test": 0}
    assert any(r.levelname == "WARNING" and "smallsrc|1" in r.getMessage() for r in caplog.records)


def test_mixed_stratum_group_is_order_independent():
    rows = []
    for source_, outcome_ in (("bail1200", "bail_granted"), ("bail1200", "bail_denied"),
                              ("ildc", "bail_granted"), ("ildc", "bail_denied")):
        for i in range(40):
            rows.append((f"{source_}-{outcome_}-{i}", source_, f"{source_} {outcome_} facts {i}", outcome_))
    rows.append(("mix-a", "bail1200", "shared mixed text", "bail_granted"))
    rows.append(("mix-b", "ildc", "shared mixed text", "bail_denied"))
    frame = build_model_frame(
        pd.DataFrame(rows, columns=["case_id", "source_dataset", "fact_summary", "outcome"]), mode="historical")
    base = make_splits(frame, 0.15, 0.15, seed=3)

    def assignment(splits):
        return {cid: name for name, df in splits.items() for cid in df["case_id"]}

    expected = assignment(base)
    assert expected["mix-a"] == expected["mix-b"]
    reordered = [frame.iloc[::-1]] + [frame.sample(frac=1, random_state=k) for k in range(5)]
    for variant in reordered:
        variant = variant.reset_index(drop=True)
        assert assignment(make_splits(variant, 0.15, 0.15, seed=3)) == expected


def test_splits_do_not_depend_on_input_row_order():
    rows = []
    for source in ("bail1200", "ildc"):
        for outcome in ("bail_granted", "bail_denied"):
            for i in range(40):
                rows.append((f"{source}-{outcome}-{i}", source, f"{source} {outcome} facts {i}", outcome))
    df = pd.DataFrame(rows, columns=["case_id", "source_dataset", "fact_summary", "outcome"])

    def assignment(unified):
        splits = make_splits(build_model_frame(unified, mode="historical"), 0.15, 0.15, seed=7)
        return pd.concat(splits.values()).set_index("case_id")["split"].to_dict()

    assert assignment(df) == assignment(df.sample(frac=1, random_state=1))
