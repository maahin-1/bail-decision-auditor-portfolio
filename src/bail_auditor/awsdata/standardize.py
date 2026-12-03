"""Court grant rates standardised for crime category and bail type. Descriptive only.

Direct standardisation over the strata every court has enough cases in. The reference mix is the
unweighted average of the courts' own stratum shares, so a per-court sample cap cannot set the weights.
Intervals redraw each court-stratum grant count from a binomial at the observed rate. Output is
aggregate counts and rates; no case-level data leaves this module.
"""
import numpy as np
import pandas as pd

STRATA = ["crime_type", "bail_type"]


def _rates(counts, grants, weights):
    """Adjusted rate per court for (courts x strata) arrays. Empty cells carry zero weight by construction."""
    with np.errstate(invalid="ignore", divide="ignore"):
        cell_rate = np.where(counts > 0, grants / counts, 0.0)
    return cell_rate @ weights


def standardized_rates(df: pd.DataFrame, *, min_cell: int = 5, n_boot: int = 2000, seed: int = 7,
                       strata=None, reference: str | None = None) -> dict:
    """df: eligible cases with `region`, `crime_type`, `bail_type`, `outcome_bin` (1 = granted).

    `strata` overrides the grouping columns (sensitivity checks only); `reference` names a court whose own stratum
    shares are the reference mix instead of the average of all courts' shares.
    """
    courts = sorted(df["region"].unique())
    if reference is not None and reference not in courts:
        raise ValueError(f"reference court {reference!r} is not one of {courts}")
    keys = df[list(strata or STRATA)].astype(str).agg("|".join, axis=1)
    grid = pd.crosstab(df["region"], keys).reindex(index=courts)
    won = pd.crosstab(df["region"], keys, values=df["outcome_bin"], aggfunc="sum").reindex(index=courts, columns=grid.columns).fillna(0)
    supported = (grid >= min_cell).all(axis=0)
    if not supported.any():
        raise ValueError("no stratum has enough cases in every court: no common support to standardise over")
    n_all, g_all = grid.to_numpy(float), won.to_numpy(float)
    cols = np.flatnonzero(supported.to_numpy())
    n, g = n_all[:, cols], g_all[:, cols]
    shares = n / n.sum(axis=1, keepdims=True)
    weights = shares[courts.index(reference)] if reference is not None else shares.mean(axis=0)
    weights = weights / weights.sum()

    point = _rates(n, g, weights)
    rng = np.random.default_rng(seed)
    with np.errstate(invalid="ignore", divide="ignore"):
        p_hat = np.where(n > 0, g / n, 0.0)
    boot = np.empty((n_boot, len(courts)))
    for b in range(n_boot):
        boot[b] = _rates(n, rng.binomial(n.astype(int), p_hat), weights)
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    spread_boot = boot.max(axis=1) - boot.min(axis=1)

    per_court_total = grid.sum(axis=1).to_numpy()
    table = pd.DataFrame({
        "court": courts,
        "n": per_court_total.astype(int),
        "n_in_support": n.sum(axis=1).astype(int),
        "crude_rate": g_all.sum(axis=1) / per_court_total,
        "adjusted_rate": point,
        "ci_low": lo,
        "ci_high": hi,
    })
    return {
        "table": table,
        "support": {"strata_total": int(grid.shape[1]), "strata_used": int(len(cols)),
                    "reference_weights": {grid.columns[c]: float(w) for c, w in zip(cols, weights)}},
        "spread": {"point": float(point.max() - point.min()),
                   "ci_low": float(np.percentile(spread_boot, 2.5)), "ci_high": float(np.percentile(spread_boot, 97.5))},
        "settings": {"min_cell": min_cell, "n_boot": n_boot, "seed": seed},
    }


def cluster_intervals(df: pd.DataFrame, *, cluster: str = "decision_year", min_cell: int = 5, n_boot: int = 2000, seed: int = 7) -> dict:
    """Interval that lets whole decision years vary (added after the 2026-10-27 statistical review).

    The binomial interval treats every order as an independent draw. Here each court's years are resampled with
    replacement, so year-to-year swings in a court's grant rate widen the interval. The support strata and the
    reference weights are those of `standardized_rates` and stay fixed. When a resample leaves a stratum empty for
    a court, that court's rate is taken over the strata it still has (weights renormalised). Few years per court
    means few clusters: treat the interval as indicative.
    """
    base = standardized_rates(df, min_cell=min_cell, n_boot=1, seed=seed)
    weights = base["support"]["reference_weights"]
    keys = list(weights)
    w = np.array([weights[k] for k in keys])
    frame = df.assign(_key=df[STRATA].astype(str).agg("|".join, axis=1))
    frame = frame[frame["_key"].isin(keys)]
    courts = sorted(frame["region"].unique())
    per_court = []
    for court in courts:
        part = frame[frame["region"] == court]
        years = sorted(part[cluster].dropna().unique())
        if len(years) < 2:
            raise ValueError(f"{court}: at least two {cluster} values are needed to resample clusters")
        n = pd.crosstab(part[cluster], part["_key"]).reindex(index=years, columns=keys).fillna(0).to_numpy(float)
        g = pd.crosstab(part[cluster], part["_key"], values=part["outcome_bin"], aggfunc="sum").reindex(index=years, columns=keys).fillna(0).to_numpy(float)
        per_court.append((n, g))
    rng = np.random.default_rng(seed)
    boot = np.empty((n_boot, len(courts)))
    for b in range(n_boot):
        for j, (n, g) in enumerate(per_court):
            pick = rng.integers(0, len(n), len(n))
            ns, gs = n[pick].sum(axis=0), g[pick].sum(axis=0)
            have = ns > 0
            boot[b, j] = float((np.where(have, gs / np.where(have, ns, 1), 0.0) * w).sum() / w[have].sum()) if have.any() else np.nan
    lo, hi = np.nanpercentile(boot, [2.5, 97.5], axis=0)
    spread = np.nanmax(boot, axis=1) - np.nanmin(boot, axis=1)
    return {
        "table": pd.DataFrame({"court": courts, "ci_low": lo, "ci_high": hi}),
        "spread": {"ci_low": float(np.nanpercentile(spread, 2.5)), "ci_high": float(np.nanpercentile(spread, 97.5))},
        "n_clusters": {c: int(len(n)) for c, (n, _) in zip(courts, per_court)},
        "settings": {"cluster": cluster, "n_boot": n_boot, "seed": seed},
    }
