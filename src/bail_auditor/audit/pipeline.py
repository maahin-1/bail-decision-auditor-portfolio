import dataclasses
import hashlib
from pathlib import Path

import pandas as pd

from .annotation import CROSSWALK, check_annotations
from .eligibility import classify_eligibility, exclusion_summary
from .groups import group_overview, main_groups, tier_groups
from .power import simulate_power
from .report import build_caveats, check_guardrails, finite_or_none, write_report_atomically
from .sensitivity import run_region_audit

REQUIRED_COLUMNS = [
    "case_id", "source_dataset", "offense_sections", "court", "outcome", "bail_type",
    "bail_cancellation_case", "crime_type", "prior_cases", "region", "special_laws", "decision_year",
    "fact_summary",
]
CSV_OUTPUTS = ("groups.csv", "region_tests.csv", "group_overview.csv", "annotation_summary.csv",
               "annotation_mismatches.csv")
STALE_OUTPUTS = CSV_OUTPUTS + ("exclusions.json", "exclusions.json.tmp", "consistency_report.json",
                                "consistency_report.json.tmp")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_audit(unified, cfg, out_dir, *, overridden=False, data_sha256=None) -> dict:
    """Region-level consistency audit. The report is written LAST so a crash never leaves a
    report next to missing or stale tables."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name in STALE_OUTPUTS:  # first, so a failed run can never leave an earlier run's results behind
        (out / name).unlink(missing_ok=True)
    missing = [c for c in REQUIRED_COLUMNS if c not in unified.columns]
    if missing:
        raise ValueError(f"unified frame missing required columns: {missing}")

    unified = unified.reset_index(drop=True)
    elig = classify_eligibility(unified, cfg)
    exclusions = exclusion_summary(elig)
    if exclusions["eligible"] == 0:
        raise ValueError("no eligible cases: nothing to audit")

    keep = elig["eligible"].to_numpy()
    df = unified[keep].reset_index(drop=True).copy()
    df["outcome_bin"] = (df["outcome"] == "bail_granted").astype(int)
    groups = main_groups(df)

    region = run_region_audit(df, cfg)
    regions = region["regions"]
    overview = group_overview(df, groups, cfg)
    ann_summary, ann_mismatch = check_annotations(df)
    power = simulate_power(df, cfg, float(df["outcome_bin"].mean()))

    all_groups = pd.Series([None] * len(unified), dtype=object)
    all_groups[keep] = groups.to_numpy()
    group_table = pd.DataFrame({
        "case_id": unified["case_id"], "eligible": elig["eligible"].to_numpy(),
        "exclusion_reason": elig["exclusion_reason"].to_numpy(), "group": all_groups.to_numpy(),
        "region": unified["region"], "court": unified["court"], "decision_year": unified["decision_year"],
    })
    group_table.sort_values("case_id", kind="stable").to_csv(out / "groups.csv", index=False)
    regions.to_csv(out / "region_tests.csv", index=False)
    overview.to_csv(out / "group_overview.csv", index=False)
    ann_summary.to_csv(out / "annotation_summary.csv", index=False)
    ann_mismatch.to_csv(out / "annotation_mismatches.csv", index=False)
    write_report_atomically(out / "exclusions.json", exclusions)

    statuses = {
        status: regions.loc[regions["status"] == status, "region"].tolist()
        for status in ("robust", "sensitive", "untestable")
    }
    cases_in_regions = {
        status: {r: sorted(df.loc[df["region"] == r, "case_id"].tolist()) for r in names}
        for status, names in statuses.items()
    }
    report = {
        "config": dataclasses.asdict(cfg),
        "config_overridden": bool(overridden),
        "data_sha256": data_sha256 or hashlib.sha256(
            unified.sort_values("case_id", kind="stable").to_csv(index=False, lineterminator="\n").encode("utf-8")
        ).hexdigest(),
        "n_cases": int(len(unified)),
        "exclusions": exclusions,
        "groups": {"n_groups": int(len(overview)), "n_insufficient": int((overview["status"] != "ok").sum())},
        "regions": regions.to_dict(orient="records"),
        "insufficient_regions": region["insufficient_regions"],
        "tier_dropped": region["tier_dropped"],
        "tier_unknown_by_crime_type": {
            k: int(v) for k, v in df.loc[tier_groups(df).isna(), "crime_type"].value_counts().items()
        },
        "peeling_converged": bool(regions["converged"].all()) if len(regions) else True,
        "findings": {
            **statuses,
            "cases_in_flagged_regions": cases_in_regions,
            "cases_note": "Every sampled case from each listed region, not only the cases that deviate.",
        },
        "power": power,
        "annotation": {
            "summary": ann_summary.to_dict(orient="records"),
            "not_checked_crime_types": sorted(set(df["crime_type"].unique()) - set(CROSSWALK)),
            "mismatch_count": int(len(ann_mismatch)),
        },
        "caveats": build_caveats(power),
        "outputs_sha256": {name: _sha256(out / name) for name in CSV_OUTPUTS + ("exclusions.json",)},
    }
    report = finite_or_none(report)  # strict (None, not NaN) in memory as well as on disk
    check_guardrails(report)
    write_report_atomically(out / "consistency_report.json", report)
    return report
