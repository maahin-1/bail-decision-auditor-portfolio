import json

import pandas as pd

from .eligibility import classify_eligibility
from .groups import main_groups
from .region_test import peeled_region_test
from .report import check_guardrails, finite_or_none, write_report_atomically

LABEL = ("POST HOC analysis, added 2026-10-12 after the pre-registered Phase 3 result (Punjab flagged but "
         "sensitive) was known. It does not change any status in consistency_report.json.")
ERA_CUTOFF = 2024


def era_groups(df):
    """Main group x decision era (before 2024 / 2024 and later / unknown)."""
    year = pd.to_numeric(df["decision_year"], errors="coerce")
    era = pd.Series("era:unknown", index=df.index, dtype=object)
    era[year < ERA_CUTOFF] = "era:pre-2024"
    era[year >= ERA_CUTOFF] = "era:2024+"
    return (main_groups(df) + " | " + era).astype(object)


def run_era_analysis(unified, cfg) -> dict:
    """Region test stratified by crime type x bail type x decision era, to see which regional
    differences survive once the 2024-25 vs earlier mix is held fixed."""
    elig = classify_eligibility(unified, cfg)
    df = unified[elig["eligible"].to_numpy()].reset_index(drop=True).copy()
    df["outcome_bin"] = (df["outcome"] == "bail_granted").astype(int)
    strata = era_groups(df)
    table, insufficient = peeled_region_test(
        df["case_id"].to_numpy(), df["outcome_bin"].to_numpy(), strata.to_numpy(), df["region"].to_numpy(),
        cfg.min_region_cases, cfg.n_perm, cfg.seed, cfg.q,
    )
    recent = pd.to_numeric(df["decision_year"], errors="coerce") >= ERA_CUTOFF
    mix = (df.assign(recent=recent).groupby("region")["recent"].agg(["mean", "size"])
           .rename(columns={"mean": "share_2024_plus", "size": "n"}).reset_index())
    report = {
        "label": LABEL,
        "config": {"n_perm": cfg.n_perm, "q": cfg.q, "seed": cfg.seed, "min_region_cases": cfg.min_region_cases},
        "n_strata": int(strata.nunique()),
        "flagged_regions": table.loc[table["flagged"], "region"].tolist(),
        "regions": table.to_dict(orient="records"),
        "insufficient_regions": insufficient,
        "era_mix_by_region": mix.to_dict(orient="records"),
    }
    report = finite_or_none(report)
    check_guardrails(report)
    return report


def write_era_outputs(report: dict, out_dir) -> None:
    from pathlib import Path

    out = Path(out_dir)
    pd.DataFrame(report["regions"]).to_csv(out / "posthoc_era_tests.csv", index=False)
    write_report_atomically(out / "posthoc_era.json", report)
