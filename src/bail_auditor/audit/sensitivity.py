import numpy as np
import pandas as pd

from .groups import history_groups, main_groups, tier_groups
from .region_test import peeled_region_test


def classify_status(main_flagged, main_direction, checks, main_converged=True):
    """Status of a region from the main analysis and the sensitivity checks.

    checks: list of (tested, flagged, direction) for each sensitivity analysis.
    `robust` needs every check tested, flagged and in the main direction. A check that
    tested the region but did not confirm it makes the flag `sensitive`; a check that could
    not test the region at all (too few cases left) makes it `untestable`. A main analysis
    that did not converge never yields a headline finding.
    """
    if not main_flagged:
        return "not flagged"
    if not main_converged:
        return "sensitive"
    verdicts = []
    for tested, flagged, direction in checks:
        if not tested:
            verdicts.append("untestable")
        elif flagged and direction == main_direction:
            verdicts.append("confirmed")
        else:
            verdicts.append("failed")
    if "failed" in verdicts:
        return "sensitive"
    if "untestable" in verdicts:
        return "untestable"
    return "robust"


def _run(df, strata, cfg):
    return peeled_region_test(
        df["case_id"].to_numpy(), df["outcome_bin"].to_numpy(), strata.to_numpy(),
        df["region"].to_numpy(), cfg.min_region_cases, cfg.n_perm, cfg.seed, cfg.q,
    )


def _lookup(table):
    return {row["region"]: row for _, row in table.iterrows()}


def _confirmed(row):
    """A sensitivity flag only counts when that analysis converged."""
    return bool(row["flagged"]) and bool(row["converged"])


def run_region_audit(df, cfg, main_strata=None):
    """`main_strata` overrides the main grouping (post-hoc checks only)."""
    main, insufficient = _run(df, main_groups(df) if main_strata is None else main_strata, cfg)
    tier_strata = tier_groups(df)
    known = tier_strata.notna()
    tier, _ = _run(df[known], tier_strata[known], cfg)
    history, _ = _run(df, history_groups(df), cfg)
    tier_by, hist_by = _lookup(tier), _lookup(history)
    tier_n = df.loc[known, "region"].value_counts()

    rows = []
    for _, m in main.iterrows():
        t, h = tier_by.get(m["region"]), hist_by.get(m["region"])
        row = m.to_dict()
        row.update(
            tier_n=int(tier_n.get(m["region"], 0)),
            tier_tested=t is not None, tier_q=float(t["q"]) if t is not None else np.nan,
            tier_flagged=_confirmed(t) if t is not None else False,
            tier_direction=t["direction"] if t is not None else None,
            history_tested=h is not None, history_q=float(h["q"]) if h is not None else np.nan,
            history_flagged=_confirmed(h) if h is not None else False,
            history_direction=h["direction"] if h is not None else None,
        )
        row["status"] = classify_status(
            bool(m["flagged"]), m["direction"],
            [(row["tier_tested"], row["tier_flagged"], row["tier_direction"]),
             (row["history_tested"], row["history_flagged"], row["history_direction"])],
            main_converged=bool(m["converged"]),
        )
        rows.append(row)
    columns = list(main.columns) + ["tier_n", "tier_tested", "tier_q", "tier_flagged", "tier_direction",
                                    "history_tested", "history_q", "history_flagged", "history_direction", "status"]
    return {
        "regions": pd.DataFrame(rows, columns=columns),
        "insufficient_regions": insufficient,
        "tier_dropped": int((~known).sum()),
    }
