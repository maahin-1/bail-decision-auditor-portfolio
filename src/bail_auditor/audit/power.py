import dataclasses

import numpy as np

from .sensitivity import run_region_audit


def simulate_power(df, cfg, base_rate, audit_fn=None):
    """Detection-limit simulation with SYNTHETIC outcomes on the REAL structure.

    `df` is the eligible-case frame (regions, crime/bail types, sections, prior history; its
    real outcomes are ignored). Every case is granted with probability `base_rate`, the only
    real-outcome quantity used (the overall grant rate, a nuisance parameter). Per trial one
    eligible region (>= cfg.min_region_cases cases) is planted `drop` lower; targets cycle
    through the regions in sorted order so each one gets trials. The FULL audit runs on the
    synthetic outcomes (main + tier + history analyses), so we report both how often the
    region is flagged by the main analysis and how often it would be a headline (robust)
    finding. Also returns the any-flag rates under a pure-noise null.
    """
    df = df.sort_values("case_id", kind="stable").reset_index(drop=True)  # row-order invariance
    counts = df["region"].astype(str).value_counts()
    eligible = sorted(r for r, c in counts.items() if c >= cfg.min_region_cases)
    result = {
        "eligible_regions": len(eligible), "base_rate": float(base_rate), "trials": cfg.power_trials,
        "n_perm": cfg.power_n_perm, "drops": {}, "null": None,
    }
    if not eligible:
        return result
    rng = np.random.default_rng(cfg.seed)
    regions = df["region"].astype(str).to_numpy()
    run_cfg = dataclasses.replace(cfg, n_perm=cfg.power_n_perm)
    frame = df.drop(columns=["outcome", "outcome_bin"], errors="ignore")

    def audit(y, seed):
        synthetic = frame.assign(outcome_bin=y.astype(int))
        return (audit_fn or run_region_audit)(synthetic, dataclasses.replace(run_cfg, seed=int(seed)))["regions"]

    def row_for(table, region):
        sel = table[table["region"].astype(str) == region]
        return sel.iloc[0] if len(sel) else None

    for drop in cfg.power_drops:
        per_region = {r: {"trials": 0, "main": 0, "robust": 0} for r in eligible}
        for k in range(cfg.power_trials):
            target = eligible[k % len(eligible)]
            p = np.where(regions == target, max(base_rate - drop, 0.0), base_rate)
            table = audit(rng.random(len(p)) < p, rng.integers(0, 2**31 - 1))
            row = row_for(table, target)
            cell = per_region[target]
            cell["trials"] += 1
            if row is not None:
                cell["main"] += bool(row["flagged"])
                cell["robust"] += bool(row["status"] == "robust")
        tested = [c for c in per_region.values() if c["trials"]]
        result["drops"][f"{drop:.2f}"] = {
            "main_power": float(np.mean([c["main"] / c["trials"] for c in tested])),
            "robust_power": float(np.mean([c["robust"] / c["trials"] for c in tested])),
            "per_region": {r: {"trials": c["trials"], "main": c["main"] / c["trials"] if c["trials"] else None,
                               "robust": c["robust"] / c["trials"] if c["trials"] else None}
                           for r, c in per_region.items()},
        }
    main_false = robust_false = 0
    for _ in range(cfg.power_trials):
        table = audit(rng.random(len(regions)) < base_rate, rng.integers(0, 2**31 - 1))
        main_false += bool(table["flagged"].any())
        robust_false += bool((table["status"] == "robust").any())
    result["null"] = {"any_main_flag_rate": main_false / cfg.power_trials,
                      "any_robust_flag_rate": robust_false / cfg.power_trials}
    return result
