"""Release checks: a dashboard build may combine inputs from one measurement generation only (spec 2026-11-11).

The current generation is "parser2+status1": the offence sections read with the fixed section reader (parser2) and each order's
cancellation status read from its heading (spec 2026-11-12), with the inclusion policy named in every result. Every
current panel (the four-court comparison, the strict Kerala reading, the eight-court card, the gap sensitivity,
Cases like this, the precedent orders) must reconcile with the features table it claims to come from, and the gap
sensitivity must name, by hash, the features table the comparison used. A stale or mixed input makes the build
fail. Nothing here reads order text; it works on counts and rates.
"""
import hashlib
import json
import math
from pathlib import Path

import pandas as pd

from ..awsdata.auditframe import _region, build_audit_frame_v2
from ..awsdata.inclusion import POLICIES, SCREENED, eligible_orders

CURRENT_GENERATION = "parser2+status1"
PROFILES = ("current", "partial")
KEYS = ["cnr", "decided", "bench"]
RATE_TOLERANCE = 1e-9
GAP_TOLERANCE = 1e-6          # percentage points


class ReleaseError(Exception):
    """The inputs do not belong to one current generation, or a required input is missing; nothing is built."""


def recount(features: pd.DataFrame, policy: str = SCREENED) -> dict:
    """Eligible orders and crude grant rate per court, recomputed from a features table the way the standardiser does."""
    eligible, _ = eligible_orders(build_audit_frame_v2(features), policy)
    courts = {}
    for court, part in eligible.groupby("court"):
        courts[_region(court)] = (int(len(part)), float((part["outcome"] == "bail_granted").mean()))
    return {"n_eligible": int(len(eligible)), "courts": courts}


def reconcile(std: dict, features: pd.DataFrame, name: str) -> list:
    """Problems if a saved standardised result is not the one this features table produces."""
    problems = []
    population = std.get("population") or {}
    policy = population.get("policy")
    if policy not in POLICIES:
        return [f"{name}: the standardised result does not name its inclusion policy (an earlier generation); rerun it on the current features table"]
    try:
        counted = recount(features, policy)
    except ValueError as error:
        return [f"{name}: {error}"]
    if population.get("eligible") != counted["n_eligible"]:
        problems.append(f"{name}: population record says {population.get('eligible')} eligible orders, the features table gives {counted['n_eligible']}")
    if int(std.get("n_eligible", -1)) != counted["n_eligible"]:
        problems.append(f"{name}: standardised result has {std.get('n_eligible')} eligible orders, its features table gives {counted['n_eligible']}")
    saved = {row["court"]: row for row in std.get("table", [])}
    if set(saved) != set(counted["courts"]):
        problems.append(f"{name}: courts differ (result {sorted(saved)}, features {sorted(counted['courts'])})")
        return problems
    for court, (n, rate) in counted["courts"].items():
        row = saved[court]
        if int(row["n"]) != n:
            problems.append(f"{name}/{court}: result has {row['n']} orders, features table gives {n}")
        elif not math.isclose(float(row["crude_rate"]), rate, abs_tol=RATE_TOLERANCE):
            problems.append(f"{name}/{court}: crude rate {row['crude_rate']!r} does not match the features table ({rate!r})")
    return problems


def check_gap_lineage(gap: dict, std_main: dict, features_sha256: str) -> list:
    """The gap sensitivity must have been run on the features table the comparison and Cases like this use."""
    problems = []
    if gap.get("features_sha256") != features_sha256:
        problems.append("gap sensitivity: it does not name this release's features table (features_sha256 missing or different); rerun scripts/sensitivity_v2.py on it")
    if int(gap.get("n_eligible", -1)) != int(std_main.get("n_eligible", -2)):
        problems.append(f"gap sensitivity: {gap.get('n_eligible')} eligible orders against {std_main.get('n_eligible')} in the comparison")
    if (gap.get("population") or {}).get("policy") != (std_main.get("population") or {}).get("policy"):
        problems.append("gap sensitivity: it was run under a different inclusion policy from the comparison")
    main = next((v for v in gap.get("variants", []) if str(v.get("id")) == "1"), None)
    if main is None:
        problems.append("gap sensitivity: no main variant (id 1)")
    elif not math.isclose(float(main["gap_points"]), float(std_main["spread"]["point"]) * 100, abs_tol=GAP_TOLERANCE):
        problems.append(f"gap sensitivity: main gap {main['gap_points']} does not equal the comparison's {float(std_main['spread']['point']) * 100}")
    return problems


def check_orders_lineage(orders_features: pd.DataFrame, features_main: pd.DataFrame) -> list:
    """The precedent orders must be built from the reread offence sections, the ones the comparison uses."""
    problems = []
    if "sections_old" not in orders_features.columns:
        problems.append("orders: the features table was not reread with the current section reader (no sections_old column)")
        return problems
    if "cancellation_status" not in orders_features.columns:
        problems.append("orders: the features table has no cancellation_status column (not the current generation)")
        return problems
    both = orders_features[KEYS + ["sections"]].merge(features_main[KEYS + ["sections"]], on=KEYS, suffixes=("", "_main"))
    if both.empty:
        problems.append("orders: no order in common with the comparison's features table, so the section reader cannot be confirmed")
    else:
        differ = int((both["sections"].fillna("") != both["sections_main"].fillna("")).sum())
        if differ:
            problems.append(f"orders: {differ} of {len(both)} shared orders have different offence sections from the comparison's table")
    return problems


def sha256_file(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def release_id(sources: dict) -> str:
    """Identity of one release: a hash of every input's name and hash. The bundle, manifest and orders file all carry it."""
    return hashlib.sha256(json.dumps(dict(sorted(sources.items())), separators=(",", ":")).encode("utf-8")).hexdigest()[:16]


def missing_inputs(required: dict) -> list:
    """Names of required inputs whose path does not exist. `required` maps a name to a path."""
    return [f"{name} ({path})" for name, path in required.items() if not Path(path).exists()]
