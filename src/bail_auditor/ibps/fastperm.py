"""Count-based stratified region test: the same statistic and null distribution as
`bail_auditor.audit.region_test.stratified_region_test`, but fast at tens of thousands of cases.

Permuting outcomes within a stratum gives the per-region grant counts of that stratum a multivariate
hypergeometric distribution, and the statistic depends only on those counts. So the counts are drawn
directly instead of shuffling and multiplying large matrices. Rows may arrive in any order.
"""
import numpy as np
import pandas as pd

from ..audit.region_test import _COLUMNS, _EPS, benjamini_hochberg


def _deviation(n_r, s_r, strata_n, strata_g, excl_n, excl_s):
    """Signed (observed - expected) grants of one region in one stratum, for a vector of draws `s_r`.

    expected = region size * grant rate of the reference cases (everyone else except excluded regions)."""
    ref_n = strata_n - n_r - excl_n
    if n_r <= 0 or ref_n <= 0:
        return np.zeros_like(s_r, dtype=float)
    ref_grants = strata_g - s_r - excl_s
    return s_r - n_r * ref_grants / ref_n


def fast_region_test(case_ids, outcome, strata, regions, min_region_cases, n_perm, seed, q,
                     exclude_from_reference=()):
    y = np.asarray(outcome, dtype=np.int64)
    s_codes, s_labels = pd.factorize(np.asarray(strata, dtype=object), sort=True)
    r_codes, r_labels = pd.factorize(np.asarray(regions, dtype=object), sort=True)
    n_strata, n_regions = len(s_labels), len(r_labels)
    cell = r_codes * n_strata + s_codes
    n = np.bincount(cell, minlength=n_regions * n_strata).reshape(n_regions, n_strata).astype(np.int64)
    g = np.bincount(cell, weights=y, minlength=n_regions * n_strata).reshape(n_regions, n_strata).astype(np.int64)

    sizes = n.sum(axis=1)
    tested = [i for i in range(n_regions) if sizes[i] >= min_region_cases]
    insufficient = sorted(str(r_labels[i]) for i in range(n_regions) if sizes[i] < min_region_cases)
    if not tested:
        return pd.DataFrame(columns=_COLUMNS), insufficient

    excluded_names = set(exclude_from_reference)
    excluded = {i for i in range(n_regions) if r_labels[i] in excluded_names}
    strata_n, strata_g = n.sum(axis=0), g.sum(axis=0)

    def excluded_for(region):
        return [e for e in excluded if e != region]

    dev_obs = {}
    for r in tested:
        ex = excluded_for(r)
        dev_obs[r] = float(sum(
            _deviation(n[r, k], g[r, k], strata_n[k], strata_g[k], n[ex, k].sum(), g[ex, k].sum())
            for k in range(n_strata)))

    rng = np.random.default_rng(seed)
    dev_perm = {r: np.zeros(n_perm) for r in tested}
    for k in range(n_strata):
        colors, grants = n[:, k], int(strata_g[k])
        if grants == 0 or grants == strata_n[k]:
            draws = np.broadcast_to(g[:, k], (n_perm, n_regions))
        else:
            draws = rng.multivariate_hypergeometric(colors, grants, size=n_perm)
        for r in tested:
            ex = excluded_for(r)
            dev_perm[r] += _deviation(n[r, k], draws[:, r], strata_n[k], strata_g[k],
                                      n[ex, k].sum(), draws[:, ex].sum(axis=1))

    rows = []
    for r in tested:
        size = int(sizes[r])
        observed = int(g[r].sum())
        expected = observed - dev_obs[r]
        at_least = int((np.abs(dev_perm[r]) >= abs(dev_obs[r]) - _EPS).sum())
        rows.append({
            "region": str(r_labels[r]), "n": size, "observed_grants": observed, "expected_grants": float(expected),
            "observed_rate": observed / size, "expected_rate": float(expected) / size,
            "diff_pp": 100.0 * dev_obs[r] / size,
            "direction": "more lenient" if dev_obs[r] > 0 else "stricter" if dev_obs[r] < 0 else "none",
            "p": (at_least + 1) / (n_perm + 1),
        })
    out = pd.DataFrame(rows)
    out["q"], out["flagged"] = benjamini_hochberg(out["p"].to_numpy(), q)
    return out[_COLUMNS], insufficient


def greedy_peeled_region_test(case_ids, outcome, strata, regions, min_region_cases, n_perm, seed, q):
    """Region test whose reference drops the most deviant flagged region, one per pass.

    Phase 3 removes every flagged region at once, which suits 14 regions but collapses with 5: one outlier
    makes all the others look deviant in pass 1, they are all removed, and nothing is left to compare with.
    Here pass 1 compares each region with all others; while some flagged region is not yet excluded, the
    flagged region with the largest absolute gap (ties by name) is added to the exclusion set and the test
    is rerun (same seed every pass). It stops when every flagged region is already excluded (`converged`),
    or after as many passes as there are tested regions. A region that is excluded is still tested, against the non-excluded regions.
    """
    kwargs = dict(min_region_cases=min_region_cases, n_perm=n_perm, seed=seed, q=q)
    table, insufficient = fast_region_test(case_ids, outcome, strata, regions, **kwargs)
    if table.empty:
        empty = {"pass1_flagged": bool, "passes": int, "reference_excluded": object, "converged": bool}
        return table.assign(**{c: pd.Series(dtype=t) for c, t in empty.items()}), insufficient
    pass1 = dict(zip(table["region"], table["flagged"]))
    excluded, passes, converged = [], 1, False
    max_passes = max(2, len(table))
    while True:
        flagged = set(table.loc[table["flagged"], "region"])
        pending = sorted(flagged - set(excluded))
        if not pending:
            converged = True
            break
        if passes >= max_passes:
            break
        gap = table.set_index("region")["diff_pp"].abs()
        excluded.append(max(pending, key=lambda r: (gap[r], r)))
        table, _ = fast_region_test(case_ids, outcome, strata, regions, exclude_from_reference=tuple(excluded),
                                    **kwargs)
        passes += 1
    table = table.copy()
    table["pass1_flagged"] = table["region"].map(pass1).astype(bool)
    table["passes"] = passes
    table["reference_excluded"] = [";".join(sorted(set(excluded) - {r})) for r in table["region"]]
    table["converged"] = converged
    return table, insufficient
