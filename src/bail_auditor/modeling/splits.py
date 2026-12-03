import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

SPLIT_NAMES = ("train", "val", "test")
MIN_GROUPS_FOR_ALL_SPLITS = 3


def make_splits(
    frame: pd.DataFrame, val_fraction: float, test_fraction: float, seed: int
) -> dict[str, pd.DataFrame]:
    """Group-aware, stratified split. A group (cases with identical text) is
    assigned whole; each stratum (source x outcome) is split in proportion so
    every source and outcome is represented in every split.
    """
    if not 0 < val_fraction + test_fraction < 1 or val_fraction <= 0 or test_fraction <= 0:
        raise ValueError("val_fraction and test_fraction must be positive and sum to < 1")

    # A group's stratum is the lexicographically smallest of its members' strata:
    # independent of row order, so the split is deterministic for mixed groups.
    group_stratum = frame.groupby("group_id", sort=True)["stratum"].min()
    rng = np.random.default_rng(seed)
    assignment = {}
    for stratum, members in group_stratum.groupby(group_stratum):
        group_ids = np.array(sorted(members.index))
        rng.shuffle(group_ids)
        n = len(group_ids)
        if n < MIN_GROUPS_FOR_ALL_SPLITS:
            logger.warning(
                "stratum %r has only %d group(s); cannot represent it in every split, "
                "assigning all to train",
                stratum,
                n,
            )
            n_test = n_val = 0
        else:
            n_test = max(1, int(round(n * test_fraction)))
            n_val = max(1, int(round(n * val_fraction)))
            while n_test + n_val > n - 1:  # always leave at least one group in train
                if n_val >= n_test and n_val > 1:
                    n_val -= 1
                else:
                    n_test -= 1
        for gid in group_ids[:n_test]:
            assignment[gid] = "test"
        for gid in group_ids[n_test : n_test + n_val]:
            assignment[gid] = "val"
        for gid in group_ids[n_test + n_val :]:
            assignment[gid] = "train"

    labelled = frame.assign(split=frame["group_id"].map(assignment))
    return {
        name: labelled[labelled["split"] == name].reset_index(drop=True)
        for name in SPLIT_NAMES
    }
