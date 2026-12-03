"""Outcome-blind power simulation for the comparison axis inside each group.

Uses only the real group / region / court structure of Bail1200 (crime_type x bail_type,
cancellation and non-regular/anticipatory cases removed). Outcomes are SYNTHETIC: every
case is drawn at one common grant rate, then one unit (region or court) is planted with a
lower rate. Real outcomes are never read.
"""
import argparse

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

MIN_UNIT = 5
Q = 0.05
rng = np.random.default_rng(7)


def load(path):
    b = pd.read_csv(path, usecols=["case_id", "court", "region", "crime_type", "bail_type",
                                   "bail_cancellation_case"])
    k = b[~b.bail_cancellation_case & b.bail_type.isin(["Regular", "Anticipatory"])]
    k = k.assign(group=k.crime_type + " | " + k.bail_type).reset_index(drop=True)
    return k


def bh(pvals, q):
    p = np.asarray(pvals)
    if p.size == 0:
        return np.zeros(0, bool)
    order = np.argsort(p)
    thresh = q * (np.arange(1, p.size + 1) / p.size)
    passed = p[order] <= thresh
    keep = np.zeros(p.size, bool)
    if passed.any():
        keep[order[: np.max(np.nonzero(passed)[0]) + 1]] = True
    return keep


def chi2_stats(sums, n, tot_n):
    """Chi-square statistic for rows of per-unit grant sums (rows = permutations)."""
    p = sums.sum(axis=1, keepdims=True) / tot_n
    p = np.clip(p, 1e-9, 1 - 1e-9)
    eg, ed = n * p, n * (1 - p)
    return (((sums - eg) ** 2) / eg + (((n - sums) - ed) ** 2) / ed).sum(axis=1)


def perm_p(y, labels, nperm=499):
    ks, inv = np.unique(labels, return_inverse=True)
    L = np.eye(len(ks))[inv]  # m x k one-hot
    n = L.sum(axis=0)
    m = len(y)
    perms = y[np.argsort(rng.random((nperm, m)), axis=1)]
    stats = chi2_stats(perms @ L, n, m)
    obs = chi2_stats((y @ L)[None, :], n, m)[0]
    return (int((stats >= obs - 1e-9).sum()) + 1) / (nperm + 1)


def structure(k, axis):
    """Testable units per option. Returns list of (group, unit) pairs."""
    col = "court" if axis == "C" else "region"
    out = []
    for g, d in k.groupby("group"):
        vc = d[col].value_counts()
        units = vc[vc >= MIN_UNIT].index.tolist()
        out.append((g, col, units, d))
    return out


def run_option(k, y, opt):
    """Return list of (group, unit_or_None, p)."""
    res = []
    for g, col, units, d in structure(k, "C" if opt == "C" else "R"):
        yy = y[d.index.values]
        lab = d[col].values
        if opt == "A":
            keep = np.isin(lab, units)
            if len(units) >= 2:
                res.append((g, None, perm_p(yy[keep], lab[keep])))
        else:
            for u in units:
                m = lab == u
                if (~m).sum() < MIN_UNIT:
                    continue
                t = [[yy[m].sum(), m.sum() - yy[m].sum()], [yy[~m].sum(), (~m).sum() - yy[~m].sum()]]
                res.append((g, u, fisher_exact(t)[1]))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="data/raw/indian_bail_judgments.csv")
    ap.add_argument("--trials", type=int, default=150)
    ap.add_argument("--p0", type=float, default=0.65)
    args = ap.parse_args()
    k = load(args.csv)
    rows = []
    for opt, label in [("A", "A region omnibus"), ("B", "B region vs rest"), ("C", "C court vs rest")]:
        col = "court" if opt == "C" else "region"
        s = structure(k, opt)
        pairs = [(g, u) for g, c, units, d in s for u in units]
        tested_cases = set()
        for g, c, units, d in s:
            if (opt == "A" and len(units) >= 2) or opt != "A":
                for u in units:
                    tested_cases |= set(d.index[d[c] == u])
        n_tests = len(run_option(k, np.ones(len(k), int), opt)) if False else None
        for delta in (0.2, 0.3, 0.4):
            hit = tot = 0
            for _ in range(args.trials):
                if not pairs:
                    break
                g, u = pairs[rng.integers(len(pairs))]
                y = (rng.random(len(k)) < args.p0).astype(int)
                m = (k.group == g) & (k[col] == u)
                y[m.values] = (rng.random(int(m.sum())) < args.p0 - delta).astype(int)
                res = run_option(k, y, opt)
                flagged = bh([r[2] for r in res], Q)
                if opt == "A":
                    hit += any(f and r[0] == g for f, r in zip(flagged, res))
                else:
                    hit += any(f and r[0] == g and r[1] == u for f, r in zip(flagged, res))
                tot += 1
            rows.append({"option": label, "delta": delta, "power": round(hit / max(tot, 1), 2)})
        fp = 0
        n_t = 0
        for _ in range(args.trials):
            y = (rng.random(len(k)) < args.p0).astype(int)
            res = run_option(k, y, opt)
            n_t = len(res)
            fp += bh([r[2] for r in res], Q).any()
        rows.append({"option": label, "delta": "null", "power": round(fp / args.trials, 3)})
        rows.append({"option": label, "delta": "n_tests", "power": n_t})
        rows.append({"option": label, "delta": "cases_testable", "power": len(tested_cases)})
    out = pd.DataFrame(rows).pivot(index="delta", columns="option", values="power")
    print(f"eligible cases={len(k)}  groups={k.group.nunique()}  base grant rate={args.p0}")
    print(out.to_string())



def stratified_region_p(k, y, min_cases=20, nperm=499):
    """Option E: per region, |observed - expected grants| given group base rates,
    permutation within groups. Returns {region: p}."""
    regs = k.region.value_counts()
    regs = regs[regs >= min_cases].index
    gid = pd.factorize(k.group)[0]
    reg_ind = {r: (k.region.values == r) for r in regs}
    ps = {}
    # permute within groups (shared across regions)
    groups = [np.nonzero(gid == g)[0] for g in np.unique(gid)]
    base = np.zeros(len(k))
    for ix in groups:
        base[ix] = y[ix].mean()
    obs = {r: abs(y[m].sum() - base[m].sum()) for r, m in reg_ind.items()}
    ge = {r: 0 for r in regs}
    for _ in range(nperm):
        yp = y.copy()
        for ix in groups:
            yp[ix] = y[rng.permutation(ix)]
        for r, m in reg_ind.items():
            ge[r] += abs(yp[m].sum() - base[m].sum()) >= obs[r] - 1e-9
    return {r: (ge[r] + 1) / (nperm + 1) for r in regs}


def run_e(trials=60, p0=0.65, path="data/raw/indian_bail_judgments.csv"):
    k = load(path)
    regs = k.region.value_counts()
    regs = regs[regs >= 20].index.tolist()
    out = {}
    for delta in (0.1, 0.2, 0.3):
        hit = 0
        for _ in range(trials):
            r = regs[rng.integers(len(regs))]
            y = (rng.random(len(k)) < p0).astype(int)
            m = (k.region == r).values
            y[m] = (rng.random(int(m.sum())) < p0 - delta).astype(int)
            p = stratified_region_p(k, y)
            keys = list(p)
            fl = bh([p[x] for x in keys], Q)
            hit += bool(fl[keys.index(r)]) if r in keys else 0
        out[delta] = round(hit / trials, 2)
    fp = 0
    for _ in range(trials):
        y = (rng.random(len(k)) < p0).astype(int)
        p = stratified_region_p(k, y)
        fp += bh(list(p.values()), Q).any()
    print(f"E stratified region: testable regions={len(regs)} (>=20 cases), cases={int(k.region.isin(regs).sum())}")
    print("power by planted whole-region drop:", out, "| null any-flag rate:", round(fp / trials, 3))


if __name__ == "__main__":
    main()
    run_e()
