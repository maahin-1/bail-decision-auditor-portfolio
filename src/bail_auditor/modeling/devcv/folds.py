"""Stratified grouped folds (protocol section `folds`): identical normalized inputs stay together, assignment is independent of row order,
and the separation is asserted, not assumed."""
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

from .protocol import canonical_sha256


class FoldError(ValueError):
    """The folds cannot be built as the protocol asks, or the assignment breaks a separation rule."""


def make_folds(frame: pd.DataFrame, n_splits: int, seed: int, shuffle: bool = True) -> pd.DataFrame:
    """case_id, group_id, label, fold (0..n_splits-1) for every case. Rows are sorted by (group_id, case_id) first, so the result is a
    function of the content and the seed, not of the order the rows arrived in."""
    ordered = frame.sort_values(["group_id", "case_id"], kind="mergesort").reset_index(drop=True)
    groups_per_class = ordered.groupby("label")["group_id"].nunique()
    if len(groups_per_class) < 2 or int(groups_per_class.min()) < n_splits:
        raise FoldError(f"{n_splits}-fold stratified grouped cross-validation is not feasible: groups per class are "
                        f"{groups_per_class.to_dict()}")
    splitter = StratifiedGroupKFold(n_splits=n_splits, shuffle=shuffle, random_state=seed if shuffle else None)
    fold = np.full(len(ordered), -1, dtype=int)
    for k, (_, held_out) in enumerate(splitter.split(np.zeros(len(ordered)), ordered["label"].to_numpy(), ordered["group_id"].to_numpy())):
        fold[held_out] = k
    out = ordered[["case_id", "group_id", "label"]].assign(fold=fold)
    return out.sort_values("case_id", kind="mergesort").reset_index(drop=True)


def check_folds(frame: pd.DataFrame, folds: pd.DataFrame, n_splits: int) -> list[dict]:
    """Raise FoldError unless the separation holds; return one summary per fold. Checks: every case is held out exactly once, the folds
    cover exactly the admitted cases, and no group has members on both sides of any fold. (Training is defined as the complement of the
    held-out part, so the two parts partition the data by construction; that is not tested separately.)"""
    if folds["case_id"].duplicated().any():
        raise FoldError("a case appears more than once in the fold manifest")
    if set(folds["case_id"]) != set(frame["case_id"]):
        raise FoldError("the fold manifest does not cover exactly the admitted cases")
    if not set(folds["fold"]) == set(range(n_splits)):
        raise FoldError(f"folds present are {sorted(set(folds['fold']))}, expected 0..{n_splits - 1}")
    joined = frame[["case_id", "group_id", "label"]].merge(folds[["case_id", "fold"]], on="case_id", validate="one_to_one")
    straddle = joined.groupby("group_id")["fold"].nunique()
    if (straddle > 1).any():
        raise FoldError(f"{int((straddle > 1).sum())} groups have members in more than one held-out fold")
    overall_share = float(joined["label"].mean())
    summary = []
    for k in range(n_splits):
        held = joined[joined["fold"] == k]
        train = joined[joined["fold"] != k]
        overlap = set(held["group_id"]) & set(train["group_id"])
        if overlap:
            raise FoldError(f"fold {k}: {len(overlap)} groups are in both the training and the held-out part")
        summary.append({
            "fold": k, "n_train": int(len(train)), "n_heldout": int(len(held)),
            "groups_train": int(train["group_id"].nunique()), "groups_heldout": int(held["group_id"].nunique()),
            "group_overlap": 0,
            "class_counts_train": {"bail_denied(0)": int((train["label"] == 0).sum()), "bail_granted(1)": int((train["label"] == 1).sum())},
            "class_counts_heldout": {"bail_denied(0)": int((held["label"] == 0).sum()), "bail_granted(1)": int((held["label"] == 1).sum())},
            "granted_share_heldout": float(held["label"].mean()),
            "granted_share_deviation": float(held["label"].mean() - overall_share),
        })
    return summary


def folds_sha256(folds: pd.DataFrame, n_splits: int, seed: int) -> str:
    pairs = sorted([str(c), int(f)] for c, f in zip(folds["case_id"], folds["fold"]))
    return canonical_sha256({"scheme": "StratifiedGroupKFold", "n_splits": n_splits, "seed": seed, "assignment": pairs})
