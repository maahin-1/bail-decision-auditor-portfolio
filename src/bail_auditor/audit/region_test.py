import numpy as np
import pandas as pd

_COLUMNS = ["region", "n", "observed_grants", "expected_grants", "observed_rate", "expected_rate",
            "diff_pp", "direction", "p", "q", "flagged"]
_EPS = 1e-9
_CHUNK = 1000


def benjamini_hochberg(pvalues, q):
    """Return (BH-adjusted q-values, flagged at level q). Empty input is allowed."""
    p = np.asarray(pvalues, dtype=float)
    m = p.size
    if m == 0:
        return np.zeros(0), np.zeros(0, dtype=bool)
    order = np.argsort(p, kind="mergesort")
    ranked = p[order] * m / np.arange(1, m + 1)
    adj_sorted = np.minimum.accumulate(ranked[::-1])[::-1]
    adj = np.empty(m)
    adj[order] = np.minimum(adj_sorted, 1.0)
    return adj, adj <= q


def stratified_region_test(case_ids, outcome, strata, regions, min_region_cases, n_perm, seed, q,
                           exclude_from_reference=()):
    """Per-region deviation of grants from what the REFERENCE regions' cases would predict.

    Within each stratum a region's grant rate is compared with the grant rate of the reference
    cases in that stratum: every other region except those in `exclude_from_reference`. A
    strongly deviant region would otherwise drag the reference and make everybody else look
    deviant in the opposite direction. Strata with no reference cases contribute nothing.
    Statistic |observed - expected|; p by permuting outcomes within strata. Cases are put in
    canonical `case_id` order first, so Monte-Carlo p-values do not depend on row order.
    """
    order = np.argsort(np.asarray(case_ids, dtype=object).astype(str), kind="stable")
    y = np.asarray(outcome, dtype=np.int64)[order]
    strata_codes = pd.factorize(np.asarray(strata, dtype=object)[order], sort=True)[0]
    region_arr = np.asarray(regions, dtype=object)[order]

    counts = pd.Series(region_arr).value_counts()
    tested = sorted(r for r, c in counts.items() if c >= min_region_cases)
    insufficient = sorted(r for r, c in counts.items() if c < min_region_cases)
    if not tested:
        return pd.DataFrame(columns=_COLUMNS), insufficient

    excluded = set(exclude_from_reference)
    onehot = np.eye(int(strata_codes.max()) + 1, dtype=np.int64)[strata_codes]  # n x K

    class _Region:
        """Permutation-invariant quantities for one region and its reference set."""

        def __init__(self, region):
            self.mask = region_arr == region
            ref = ~self.mask & ~np.isin(region_arr, list(excluded - {region}))
            self.ref_mask = ref
            self.region_onehot = onehot[self.mask]
            self.ref_onehot = onehot[ref]
            self.n_rg = self.region_onehot.sum(axis=0)
            ref_n = self.ref_onehot.sum(axis=0)
            self.valid = (self.n_rg > 0) & (ref_n > 0)
            self.safe_ref_n = np.where(ref_n > 0, ref_n, 1)

        def deviation(self, outcomes):
            """Signed (observed - expected) grants for each row of `outcomes`."""
            s_rg = outcomes[:, self.mask] @ self.region_onehot
            ref_rate = (outcomes[:, self.ref_mask] @ self.ref_onehot) / self.safe_ref_n
            return np.where(self.valid, s_rg - self.n_rg * ref_rate, 0.0).sum(axis=1)

    regs = {r: _Region(r) for r in tested}
    dev_obs = {r: float(regs[r].deviation(y[None, :])[0]) for r in tested}

    rng = np.random.default_rng(seed)
    group_idx = [np.nonzero(strata_codes == c)[0] for c in np.unique(strata_codes)]
    at_least = {r: 0 for r in tested}
    done = 0
    while done < n_perm:
        block = min(_CHUNK, n_perm - done)
        perm = np.empty((block, len(y)), dtype=np.int64)
        for ix in group_idx:
            shuffle = np.argsort(rng.random((block, len(ix))), axis=1)
            perm[:, ix] = y[ix][shuffle]
        for r, reg in regs.items():
            at_least[r] += int((np.abs(reg.deviation(perm)) >= abs(dev_obs[r]) - _EPS).sum())
        done += block

    rows = []
    for r in tested:
        n = int(regs[r].mask.sum())
        observed = int(y[regs[r].mask].sum())
        expected = observed - dev_obs[r]
        rows.append({
            "region": r, "n": n, "observed_grants": observed,
            "expected_grants": float(expected),
            "observed_rate": observed / n, "expected_rate": float(expected) / n,
            "diff_pp": 100.0 * dev_obs[r] / n,
            "direction": "more lenient" if dev_obs[r] > 0 else "stricter" if dev_obs[r] < 0 else "none",
            "p": (at_least[r] + 1) / (n_perm + 1),
        })
    out = pd.DataFrame(rows)
    out["q"], out["flagged"] = benjamini_hochberg(out["p"].to_numpy(), q)
    return out[_COLUMNS], insufficient


MAX_PASSES = 5
_PEEL_COLUMNS = ["pass1_flagged", "passes", "reference_excluded", "converged"]


def peeled_region_test(case_ids, outcome, strata, regions, min_region_cases, n_perm, seed, q):
    """Region test whose reference excludes the other flagged regions, iterated to a fixed point.

    Pass 1 compares each region with all others. Every later pass removes the regions flagged
    in the previous pass from the others' reference (a flagged region is still compared with
    the unflagged ones), until the flagged set equals the exclusion set it was computed with
    (a fixed point). Without this, one extreme region makes the rest look deviant in the
    opposite direction. Same seed every pass. The returned frame is the final computed pass
    plus `pass1_flagged`, `passes`, `reference_excluded` (the other regions that pass left out
    of that row's reference) and `converged`. `converged` is False when the process oscillated
    or hit MAX_PASSES; callers must not treat such flags as headline findings. p-values of
    later passes are conditional on the data-chosen exclusion set (and the permutation still
    shuffles the excluded regions' cases), so they are slightly optimistic.
    """
    kwargs = dict(min_region_cases=min_region_cases, n_perm=n_perm, seed=seed, q=q)
    table, insufficient = stratified_region_test(case_ids, outcome, strata, regions, **kwargs)
    if table.empty:
        empty = {"pass1_flagged": bool, "passes": int, "reference_excluded": object, "converged": bool}
        return table.assign(**{c: pd.Series(dtype=t) for c, t in empty.items()}), insufficient
    pass1 = dict(zip(table["region"], table["flagged"]))
    flagged = frozenset(r for r, f in pass1.items() if f)
    used = frozenset()  # exclusion set the latest table was computed with
    passes, seen = 1, {flagged}
    converged = not flagged  # nothing flagged in pass 1: nothing to peel
    while flagged and passes < MAX_PASSES:
        used = flagged
        table, _ = stratified_region_test(case_ids, outcome, strata, regions,
                                          exclude_from_reference=used, **kwargs)
        passes += 1
        flagged = frozenset(table.loc[table["flagged"], "region"])
        if flagged == used:
            converged = True
            break
        if flagged in seen:
            break
        seen.add(flagged)
    table = table.copy()
    table["pass1_flagged"] = table["region"].map(pass1).astype(bool)
    table["passes"] = passes
    table["reference_excluded"] = [";".join(sorted(used - {r})) for r in table["region"]]
    table["converged"] = converged
    return table, insufficient
