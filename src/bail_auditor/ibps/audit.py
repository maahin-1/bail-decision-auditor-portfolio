"""Court-level consistency audit on the IBPS copy (design spec sections 4, 5 and 7).

Same decision structure as the Phase 3 region audit with one more sensitivity check (filing year) and a
minimum-gap rule for headline findings. Separate outputs; Phase 3 artifacts are never touched.
"""
import dataclasses
import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..audit.groups import group_overview, history_groups, main_groups, tier_groups
from ..audit.power import simulate_power
from ..audit.report import check_guardrails, finite_or_none, write_report_atomically
from ..audit.sensitivity import classify_status
from .fastperm import greedy_peeled_region_test
from .prepare import prepare, year_groups

CSV_OUTPUTS = ("court_tests.csv", "group_overview.csv")
STALE_OUTPUTS = CSV_OUTPUTS + ("exclusions.json", "exclusions.json.tmp", "ibps_report.json", "ibps_report.json.tmp")
BELOW_FLOOR = "below minimum gap"


@dataclass(frozen=True)
class IbpsConfig:
    """Frozen before the real run (design spec 2026-10-13). Do not change after seeing results."""

    min_region_cases: int = 20
    min_group_cases: int = 5
    q: float = 0.05
    n_perm: int = 9999
    seed: int = 7
    min_gap_pp: float = 10.0
    year_band_start: int = 2010
    year_band_width: int = 3
    power_trials: int = 100
    power_n_perm: int = 999
    power_drops: tuple = (0.05, 0.10, 0.20)


# Manual label audit (design spec section 5), read 2026-10-13: 60 eligible cases drawn with pandas
# `sample(random_state=2026)`; the extracted outcome was compared with the extracted reasoning text (not the
# original judgments). One label contradicts its reasoning (wrong); six are arguable (mixed results for several
# petitioners, dismissed as infructuous, surrender-and-apply orders labelled inconsistently, truncated
# reasoning). 53 clearly correct is one short of the pre-registered bar of 54, and the arguable calls are the
# reader's judgment, so the verdict is sensitive to a single case.
LABEL_AUDIT = {"n": 60, "seed": 2026, "min_correct": 54, "correct": 53, "arguable": 6, "wrong": 1,
               "read_on": "2026-10-13"}


def _run(df, strata, cfg):
    return greedy_peeled_region_test(
        df["case_id"].to_numpy(), df["outcome_bin"].to_numpy(), strata.to_numpy(), df["region"].to_numpy(),
        cfg.min_region_cases, cfg.n_perm, cfg.seed, cfg.q,
    )


def _lookup(table):
    return {row["region"]: row for _, row in table.iterrows()}


def run_court_audit(df, cfg):
    """Main analysis plus tier, history and filing-year checks. `df` needs the prepared columns."""
    main, insufficient = _run(df, main_groups(df), cfg)
    tier_strata = tier_groups(df)
    known = tier_strata.notna()
    checks = {
        "tier": _run(df[known], tier_strata[known], cfg)[0],
        "history": _run(df, history_groups(df), cfg)[0],
        "year": _run(df, year_groups(df), cfg)[0],
    }
    by = {name: _lookup(table) for name, table in checks.items()}
    tier_n = df.loc[known, "region"].value_counts()

    rows = []
    for _, m in main.iterrows():
        row = m.to_dict()
        row["tier_n"] = int(tier_n.get(m["region"], 0))
        verdicts = []
        for name in ("tier", "history", "year"):
            t = by[name].get(m["region"])
            row[f"{name}_tested"] = t is not None
            row[f"{name}_q"] = float(t["q"]) if t is not None else np.nan
            row[f"{name}_flagged"] = bool(t["flagged"]) and bool(t["converged"]) if t is not None else False
            row[f"{name}_direction"] = t["direction"] if t is not None else None
            verdicts.append((row[f"{name}_tested"], row[f"{name}_flagged"], row[f"{name}_direction"]))
        status = classify_status(bool(m["flagged"]), m["direction"], verdicts, main_converged=bool(m["converged"]))
        if status == "robust" and abs(m["diff_pp"]) < cfg.min_gap_pp:
            status = BELOW_FLOOR
        row["status"] = status
        rows.append(row)
    columns = list(main.columns) + ["tier_n"] + [f"{n}_{s}" for n in ("tier", "history", "year")
                                                  for s in ("tested", "q", "flagged", "direction")] + ["status"]
    return {"regions": pd.DataFrame(rows, columns=columns), "insufficient_regions": insufficient,
            "tier_dropped": int((~known).sum())}


def label_gate(label_audit: dict) -> dict:
    correct = label_audit.get("correct")
    if correct is None:
        return {"reliable": None, "reason": "the label audit has not been done yet; no headline finding is allowed"}
    ok = correct >= label_audit["min_correct"]
    return {"reliable": ok,
            "reason": None if ok else f"outcome labels unreliable: {correct} of {label_audit['n']} correct, "
                                      f"{label_audit['min_correct']} required"}


def build_caveats(power: dict, gate: dict, cfg: IbpsConfig) -> list:
    caveats = [
        "Third-party copy of the IBPS dataset of unknown provenance; its outcomes were extracted from judgments by "
        "an unknown process. These results describe this copy, not the courts.",
        "Only five High Courts (Kerala, Jharkhand, Bombay, Allahabad, Chhattisgarh), filing years 2010 to 2021, "
        "regular and anticipatory bail only. How cases came to be included is unknown, and Chhattisgarh has almost "
        "no regular-bail cases.",
        "Crime type is derived from the statute list, not annotated; hurt sections are grouped under Others and "
        "domestic violence is not derived. Custody period, age and health are too often missing to use.",
        "Associations only. A flag is a signal to read the judgments of that court, not evidence of bias; absence "
        f"of a flag is not evidence of consistency. A headline finding needs the main analysis plus the tier, "
        f"history and filing-year analyses to agree, and a gap of at least {cfg.min_gap_pp:.0f} points.",
        "Large samples make small differences statistically significant, which is why a minimum gap is required "
        "for a headline finding.",
    ]
    if gate["reason"]:
        caveats.insert(0, "Headline findings are blocked: " + gate["reason"] + ".")
    drops = power.get("drops", {})
    if drops:
        parts = "; ".join(
            f"{float(k) * 100:.0f}-point drop in one court: flagged by the main analysis in "
            f"{v['main_power'] * 100:.0f}% of simulated trials, a headline finding in {v['robust_power'] * 100:.0f}%"
            for k, v in drops.items())
        caveats.append("Detection limit (synthetic outcomes on the real structure): " + parts + ".")
    return caveats


def run_ibps_audit(raw, cfg, out_dir, *, data_sha256=None, label_audit=None) -> dict:
    """Outputs are written last-report-last; stale outputs are cleared first."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name in STALE_OUTPUTS:
        (out / name).unlink(missing_ok=True)
    label_audit = LABEL_AUDIT if label_audit is None else label_audit

    df, counts = prepare(raw, cfg.year_band_start, cfg.year_band_width)
    if counts["eligible"] == 0:
        raise ValueError("no eligible cases: nothing to audit")
    audit = run_court_audit(df, cfg)
    courts = audit["regions"]
    overview = group_overview(df, main_groups(df), cfg)
    power = simulate_power(df, cfg, float(df["outcome_bin"].mean()), audit_fn=run_court_audit)
    gate = label_gate(label_audit)

    courts.to_csv(out / "court_tests.csv", index=False)
    overview.to_csv(out / "group_overview.csv", index=False)
    write_report_atomically(out / "exclusions.json", counts)

    status_lists = {s: courts.loc[courts["status"] == s, "region"].tolist()
                    for s in ("robust", BELOW_FLOOR, "sensitive", "untestable")}
    report = {
        "label": "Separate analysis on a third-party dataset copy, 2026-10-13. Not part of the pre-registered "
                 "Phase 3 audit.",
        "config": dataclasses.asdict(cfg),
        "data_sha256": data_sha256 or hashlib.sha256(
            df.sort_values("case_id").to_csv(index=False, lineterminator="\n").encode("utf-8")).hexdigest(),
        "counts": counts,
        "groups": {"n_groups": int(len(overview)), "n_insufficient": int((overview["status"] != "ok").sum())},
        "courts": courts.to_dict(orient="records"),
        "insufficient_courts": audit["insufficient_regions"],
        "tier_dropped": audit["tier_dropped"],
        "peeling_converged": bool(courts["converged"].all()) if len(courts) else True,
        "findings": {**status_lists, "headline": status_lists["robust"] if gate["reliable"] else []},
        "label_audit": {**label_audit, **gate},
        "power": power,
        "caveats": build_caveats(power, gate, cfg),
        "outputs_sha256": {name: hashlib.sha256((out / name).read_bytes()).hexdigest()
                           for name in CSV_OUTPUTS + ("exclusions.json",)},
    }
    report = finite_or_none(report)
    check_guardrails(report)
    write_report_atomically(out / "ibps_report.json", report)
    return report
