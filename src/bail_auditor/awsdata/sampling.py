"""Frozen sampling plans for annotation and measurement audits (spec 2026-11-12; handoff P1-1).

A plan is data. It must be frozen (hashed, with every required field filled) BEFORE any sample is drawn, and a sample records the
plan hash, so a drawn sample can always be traced to the exact plan that produced it. Numeric acceptance bars and the pass and
abstain rules are not invented here: a plan template leaves them null, `freeze` refuses until a reviewer has filled them, and the
frozen file is then never edited (a revision is a new plan id). Shortfalls (a stratum with fewer orders than planned) are
reported, never silently shrunk. Replacement draws from a reserve fixed in advance, in seeded order, and is recorded.

Sampling contract `hash_rank_v1` (selection) and `sample_report_v2` (what the report binds). The draw depends on the SET of order
identities and the plan, never on row order: every order gets a rank key SHA-256("hash_rank_v1|seed|stratum|order_uid"); within a
stratum the orders are sorted by that key, the first `per_stratum` are the primaries and the next `reserve_per_stratum` the
reserves. Each stratum therefore has its own deterministic stream, independent of other strata and of how the frame was ordered.
Within a stratum this is a simple random sample without replacement (the keys are uniform), so the inclusion probability of a
primary is per_stratum over the stratum population.

Frame binding `frame_binding_v2`. A sample is bound to the frame CONTENT it was drawn from, over a declared schema, not just to the
strata columns: the order identity, the plan's strata columns, every measurement a scorer may compare against (`BOUND_MEASURED`),
the domain-membership and sampling-exclusion fields (`BOUND_FLAGS` and any `in_*` column) and any extra column the caller names with
`bind_columns`. The hash is over those columns with rows sorted by order_uid, so it ignores row order and sees any changed value. A
column outside the schema (for example a path to the PDF) is not bound and must not be used for scoring. `verify_frame` re-derives
the hash and also refuses a frame that now carries a schema column the sample was not bound to. Scoring takes its reference column
through `bound_series`, which re-verifies the frame, so a reference cannot silently come from different content than the draw.

The report records the algorithm, seed, plan hash, frame binding, stratum sizes, wanted and actual draw sizes, shortages, inclusion
probabilities and a hash of the selected orders; `sample_id` hashes all of it, so a sheet, key or ledger can prove which draw it
belongs to, and `verify_report` re-derives it. The report is the root of the hash chain: the chain detects an inconsistent or
partly edited artifact; it does not detect a coordinated rewrite of every artifact at once. Nothing is redrawn or overwritten here.

The effective-sample ledger (`effective_sample_ledger_v2`) records each drawn order's role. `validate_ledger` is the single check
every consumer uses: it re-derives roles, replacement links, the active set and every cached count from the item records and the
draw, and rejects any contradiction. A cached summary is never trusted.
"""
import hashlib
import json
import math

import pandas as pd

REQUIRED = ["plan_id", "purpose", "strata_columns", "per_stratum", "reserve_per_stratum", "seed", "replacement_policy",
            "expected_margin_at_p", "subgroup_minimum", "pass_rule", "abstain_rule", "approved_by"]
FREEZE_FIELDS = REQUIRED + ["frozen_on", "plan_sha256"]


class PlanError(Exception):
    """A plan is incomplete, edited after freezing, or a draw was attempted from an unfrozen plan."""


def wilson_half_width(n: int, p: float = 0.5, z: float = 1.96) -> float:
    """Half-width of the Wilson interval for a proportion p observed on n items (the margin a stratum of n can support)."""
    if n <= 0:
        raise ValueError("n must be positive")
    denom = 1 + z * z / n
    return z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom


def n_for_margin(margin: float, p: float = 0.5, z: float = 1.96) -> int:
    """Smallest n whose Wilson half-width at p is at most `margin`."""
    n = 1
    while wilson_half_width(n, p, z) > margin:
        n += 1
        if n > 100000:
            raise ValueError("margin too small")
    return n


def _digest(plan: dict) -> str:
    body = {k: v for k, v in plan.items() if k not in ("plan_sha256", "frozen_on")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def freeze(plan: dict, frozen_on: str) -> dict:
    """A frozen copy: refuses a plan with any required field null or empty. A plan may name further fields in `also_required`
    (reviewer decisions specific to that review); they are enforced the same way. The hash covers everything but itself and the date."""
    named = list(plan.get("also_required") or [])
    empty = [k for k in REQUIRED + named if plan.get(k) in (None, "", [], {})]
    if empty:
        raise PlanError(f"cannot freeze: required fields are empty: {empty}")
    if not frozen_on:
        raise PlanError("cannot freeze without a date")
    frozen = {**plan, "frozen_on": frozen_on}
    frozen["plan_sha256"] = _digest(frozen)
    return frozen


def check_frozen(plan: dict) -> None:
    if not plan.get("plan_sha256") or not plan.get("frozen_on"):
        raise PlanError("the plan is not frozen")
    if plan["plan_sha256"] != _digest(plan):
        raise PlanError("the plan was edited after it was frozen")


ALGORITHM = "hash_rank_v1"
REPORT_VERSION = "sample_report_v2"
FRAME_BINDING = "frame_binding_v2"
LEDGER_VERSION = "effective_sample_ledger_v2"
ROLES = ("primary_usable", "primary_unusable", "reserve_activated", "reserve_unused", "reserve_unusable")
ACTIVE_ROLES = ("primary_usable", "reserve_activated")
UNUSABLE_ROLES = ("primary_unusable", "reserve_unusable")

# The declared schema of frame content a sample is bound to (besides order_uid and the plan's strata columns).
BOUND_MEASURED = ["court", "bench", "year", "decided", "mapped", "bail_type", "extraction_status", "cancellation_status", "cancellation_basis"]
BOUND_FLAGS = ["in_source_population", "in_headline", "sampling_exclusion_reason"]
BOUND_PREFIX = "in_"


def _count(rule, stratum_key, default):
    return int(rule.get(stratum_key, rule.get("default", default))) if isinstance(rule, dict) else int(rule)


def _rank_key(seed, label: str, uid: str) -> str:
    return hashlib.sha256(f"{ALGORITHM}|{seed}|{label}|{uid}".encode("utf-8")).hexdigest()


def frame_content_sha256(frame: pd.DataFrame, columns: list[str]) -> str:
    """Hash of the frame's content over the given columns, independent of row order (rows sorted by order_uid)."""
    ordered = frame.sort_values("order_uid", kind="stable")
    csv = ordered[list(columns)].astype(str).to_csv(index=False, lineterminator="\n")
    return hashlib.sha256(csv.encode("utf-8")).hexdigest()


def _declared_columns(frame: pd.DataFrame, strata_columns, extra) -> list[str]:
    """Columns a sample must be bound to: identity, strata, extra named columns, and every declared-schema column the frame carries."""
    present = {c for c in frame.columns if c in BOUND_MEASURED or c in BOUND_FLAGS or c.startswith(BOUND_PREFIX)}
    return sorted({"order_uid"} | set(strata_columns) | set(extra) | present)


def _frame_identity(frame: pd.DataFrame, plan: dict, extra=()) -> dict:
    missing = [c for c in extra if c not in frame.columns]
    if missing:
        raise PlanError(f"bind_columns names columns the frame lacks: {missing}")
    columns = _declared_columns(frame, plan["strata_columns"], extra)
    return {"binding_version": FRAME_BINDING, "rows": int(len(frame)),
            "order_uid_hash": hashlib.sha256("\n".join(sorted(frame["order_uid"])).encode("utf-8")).hexdigest(),
            "strata_columns": list(plan["strata_columns"]), "extra_bound_columns": sorted(extra),
            "bound_columns": columns, "content_sha256": frame_content_sha256(frame, columns)}


def _canonical_sha256(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


_REPORT_BOUND = ("report_version", "algorithm", "seed", "plan_sha256", "frame", "frame_manifest_sha256", "selected_sha256", "strata")


def verify_report(report: dict) -> None:
    """Refuse a report whose sample_id is not the hash of its own content (an edited seed, frame binding, strata or selection)."""
    if report.get("report_version") != REPORT_VERSION:
        raise PlanError(f"the report is not a {REPORT_VERSION} report (it predates the frame and ledger binding); redraw into a new plan id")
    absent = [k for k in _REPORT_BOUND if k not in report]
    if absent:
        raise PlanError(f"the report lacks {absent}")
    if _canonical_sha256({k: report[k] for k in _REPORT_BOUND}) != report.get("sample_id"):
        raise PlanError("the report's sample_id is not the hash of its content; the report was edited")


def verify_frame(frame: pd.DataFrame, report: dict) -> None:
    """Refuse a frame whose bound content differs from the one a sample was drawn from, even when every order_uid is the same, and a
    frame that now carries a declared-schema column the sample was not bound to."""
    verify_report(report)
    binding = report["frame"]
    if binding.get("binding_version") != FRAME_BINDING:
        raise PlanError("the report's frame binding is not frame_binding_v2")
    absent = [c for c in binding["bound_columns"] if c not in frame.columns]
    if absent:
        raise PlanError(f"the frame lacks bound columns {absent}")
    unbound = sorted(set(_declared_columns(frame, binding["strata_columns"], binding["extra_bound_columns"])) - set(binding["bound_columns"]))
    if unbound:
        raise PlanError(f"the frame carries declared-schema columns the sample was not bound to: {unbound}")
    if frame["order_uid"].duplicated().any():
        raise PlanError("the frame has repeated order_uid values")
    now = {"rows": int(len(frame)), "order_uid_hash": hashlib.sha256("\n".join(sorted(frame["order_uid"])).encode("utf-8")).hexdigest(),
           "content_sha256": frame_content_sha256(frame, binding["bound_columns"])}
    for key in ("rows", "order_uid_hash", "content_sha256"):
        if now[key] != binding[key]:
            raise PlanError(f"the frame differs from the one this sample was drawn from ({key} changed); a sample is tied to its frame's content")


def verify_bound_frame(frame: pd.DataFrame, report: dict, *, manifest: dict | None = None) -> None:
    """Re-verify a frame against the draw at the time it is used: its bound content, and, when the draw named a frame manifest, that
    manifest's digest and the frame's agreement with it (flags, exclusions and summary counts included)."""
    verify_frame(frame, report)
    expected = report.get("frame_manifest_sha256")
    if expected:
        if manifest is None:
            raise PlanError("this sample was drawn against a frame manifest; supply it so the frame can be re-verified at scoring time")
        from .review_frame import CoverageError, verify_frame_matches_manifest
        if manifest.get("manifest_sha256") != expected:
            raise PlanError("the supplied manifest is not the one this sample was drawn against")
        try:
            verify_frame_matches_manifest(frame, manifest)
        except CoverageError as error:
            raise PlanError(str(error)) from error
    elif manifest is not None:
        raise PlanError("this sample was drawn without a frame manifest; one cannot be attached afterwards")


def bound_series(frame: pd.DataFrame, report: dict, column: str, *, manifest: dict | None = None) -> pd.Series:
    """A reference column indexed by order_uid, taken from a frame that is re-verified now against the draw (and its manifest, when the
    draw named one). Scorers accept a reference only in this form, so a scored field or membership flag cannot differ from what was
    sampled. The result carries the sample id and content hash it was verified against."""
    verify_bound_frame(frame, report, manifest=manifest)
    if column not in report["frame"]["bound_columns"]:
        raise PlanError(f"{column} is not a bound column of this sample; name it in bind_columns when drawing")
    series = frame.set_index("order_uid")[column].copy()
    series.attrs = {"bound_to_sample_id": report["sample_id"], "frame_content_sha256": report["frame"]["content_sha256"], "column": column}
    return series


def draw(frame: pd.DataFrame, plan: dict, *, strict: bool = False, frame_manifest: dict | None = None, bind_columns=()) -> tuple[pd.DataFrame, dict]:
    """(sample, report) under `hash_rank_v1`. `frame` needs order_uid and the plan's strata columns. Each stratum gives per_stratum
    primary orders and reserve_per_stratum reserve orders (is_reserve True), by rank key. A short stratum is reported in `shortfalls`
    (primaries) and `reserve_shortfalls`. If a frame manifest (awsdata.review_frame) is given, the frame must match it. The report
    binds the frame's declared-schema content plus any `bind_columns` (columns a scorer will use as a reference)."""
    check_frozen(plan)
    missing = [c for c in ["order_uid"] + list(plan["strata_columns"]) if c not in frame.columns]
    if missing:
        raise PlanError(f"the frame lacks columns {missing}")
    if frame["order_uid"].duplicated().any():
        raise PlanError("the frame has repeated order_uid values")
    extra = set(bind_columns)
    if frame_manifest is not None:
        from .review_frame import CoverageError, verify_frame_matches_manifest
        try:
            verify_frame_matches_manifest(frame, frame_manifest)
        except CoverageError as error:
            raise PlanError(str(error)) from error
        extra |= set(frame_manifest["bound_content"]["columns"]) - {"order_uid"}
    parts, shortfalls, reserve_shortfalls, strata = [], {}, {}, {}
    for values, group in frame.groupby(list(plan["strata_columns"]), dropna=False, sort=True):
        label = "|".join(str(v) for v in (values if isinstance(values, tuple) else (values,)))
        want_primary = _count(plan["per_stratum"], label, 0)
        want_reserve = _count(plan["reserve_per_stratum"], label, 0)
        keyed = group.assign(_key=[_rank_key(plan["seed"], label, uid) for uid in group["order_uid"]]).sort_values(["_key", "order_uid"], kind="stable")
        take = keyed.iloc[:want_primary + want_reserve].drop(columns="_key").copy()
        take["stratum"] = label
        take["rank_in_stratum"] = range(len(take))
        take["is_reserve"] = [i >= want_primary for i in range(len(take))]
        population = int(len(group))
        take["inclusion_probability"] = min(1.0, want_primary / population) if population else 0.0
        primary_n, reserve_n = int((~take["is_reserve"]).sum()), int(take["is_reserve"].sum())
        if want_primary > population:
            shortfalls[label] = {"wanted": want_primary, "available": population}
        if reserve_n < want_reserve:
            reserve_shortfalls[label] = {"wanted": want_reserve, "available": reserve_n}
        strata[label] = {"population": population, "wanted_primary": want_primary, "wanted_reserve": want_reserve, "primary": primary_n,
                         "reserve": reserve_n, "inclusion_probability": float(take["inclusion_probability"].iloc[0]) if len(take) else 0.0}
        parts.append(take)
    if shortfalls and strict:
        raise PlanError(f"strata with too few orders: {shortfalls}")
    sample = pd.concat(parts, ignore_index=True) if parts else frame.iloc[0:0].assign(stratum="", is_reserve=False, rank_in_stratum=0, inclusion_probability=0.0)
    identity = _frame_identity(frame, plan, extra)
    selected = _selected_sha256([[r.order_uid, r.stratum, bool(r.is_reserve), int(r.rank_in_stratum)] for r in sample.itertuples()])
    body = {"report_version": REPORT_VERSION, "algorithm": ALGORITHM, "seed": plan["seed"], "plan_sha256": plan["plan_sha256"], "frame": identity,
            "frame_manifest_sha256": None if frame_manifest is None else frame_manifest.get("manifest_sha256"), "selected_sha256": selected, "strata": strata}
    report = {**body, "sample_id": _canonical_sha256(body), "shortfalls": shortfalls, "reserve_shortfalls": reserve_shortfalls,
              "expected_margin_by_stratum": {k: round(wilson_half_width(v["primary"], plan["expected_margin_at_p"]), 4) for k, v in strata.items() if v["primary"]}}
    return sample, report


def _selected_sha256(selected: list) -> str:
    return hashlib.sha256(json.dumps(sorted(selected), separators=(",", ":")).encode("utf-8")).hexdigest()


def replace_unusable(sample: pd.DataFrame, unusable: set) -> tuple[pd.DataFrame, list]:
    """Swap unusable primary items (unreadable file, wrong document) for reserve items of the same stratum, in the drawn order.
    Returns (the usable primary set, the replacement log). A stratum whose reserve runs out is reported in the log, not hidden."""
    primaries = sample[~sample["is_reserve"]].sort_values(["stratum", "rank_in_stratum"] if "rank_in_stratum" in sample.columns else ["stratum"], kind="stable")
    reserves = {k: list(g.sort_values("rank_in_stratum")["order_uid"]) if "rank_in_stratum" in g.columns else list(g["order_uid"])
                for k, g in sample[sample["is_reserve"]].groupby("stratum")}
    keep, log = [], []
    for row in primaries.itertuples():
        if row.order_uid not in unusable:
            keep.append(row.order_uid)
            continue
        pool = reserves.get(row.stratum, [])
        pool = [u for u in pool if u not in unusable and u not in keep]
        if pool:
            keep.append(pool[0])
            reserves[row.stratum] = [u for u in reserves[row.stratum] if u != pool[0]]
            log.append({"stratum": row.stratum, "replaced": row.order_uid, "with": pool[0]})
        else:
            log.append({"stratum": row.stratum, "replaced": row.order_uid, "with": None})
    return sample[sample["order_uid"].isin(keep)].copy(), log


def _assign_roles(sample: pd.DataFrame, reasons: dict) -> list[dict]:
    """Roles, replacement links and ranks for every drawn order, derived from the draw and the unusable set alone."""
    _, log = replace_unusable(sample, set(reasons))
    replacement = {entry["replaced"]: entry["with"] for entry in log}
    activated = {v: k for k, v in replacement.items() if v}
    rows = []
    for r in sample.itertuples():
        uid = r.order_uid
        if not r.is_reserve:
            role = "primary_unusable" if uid in reasons else "primary_usable"
            rows.append({"order_uid": uid, "stratum": r.stratum, "rank_in_stratum": int(r.rank_in_stratum), "role": role, "reason": reasons.get(uid, ""),
                         "replaced_by": replacement.get(uid) if uid in reasons else None, "replaces": None})
        else:
            role = "reserve_activated" if uid in activated else ("reserve_unusable" if uid in reasons else "reserve_unused")
            rows.append({"order_uid": uid, "stratum": r.stratum, "rank_in_stratum": int(r.rank_in_stratum), "role": role, "reason": reasons.get(uid, ""),
                         "replaced_by": None, "replaces": activated.get(uid)})
    return rows


def _summaries(rows: list[dict]) -> dict:
    """Every cached figure of a ledger, derived from its item records."""
    by_stratum = {}
    for r in rows:
        by_stratum.setdefault(r["stratum"], {role: 0 for role in ROLES})[r["role"]] += 1
    return {"active": sorted(r["order_uid"] for r in rows if r["role"] in ACTIVE_ROLES),
            "counts": {role: sum(1 for r in rows if r["role"] == role) for role in ROLES}, "by_stratum": by_stratum,
            "unreplaced_primaries": sorted(r["order_uid"] for r in rows if r["role"] == "primary_unusable" and not r["replaced_by"])}


def build_ledger(sample: pd.DataFrame, report: dict, unusable: dict | set | None = None) -> dict:
    """Effective-sample ledger: every drawn order with its role, who replaced whom, and the active set that may be scored.

    `unusable` maps order_uid to a reason (or is a set): files that cannot be read, the wrong document. The active set is the usable
    primaries plus the reserves activated, in the drawn order, for each unusable primary. A reserve that was never needed is
    `reserve_unused`; a primary with no reserve left to replace it stays visible as `primary_unusable` with `replaced_by` null, so the
    population mass of an unreadable order is kept in the record and a reader can see the shortage. Reserves are never active merely
    because someone labelled them. The ledger is validated against the draw before it is returned."""
    reasons = {u: "unusable" for u in unusable} if isinstance(unusable, set) else {u: (reason or "unusable") for u, reason in (unusable or {}).items()}
    unknown = set(reasons) - set(sample["order_uid"])
    if unknown:
        raise PlanError(f"{len(unknown)} unusable orders are not in the sample")
    rows = _assign_roles(sample, reasons)
    ledger = {"ledger_version": LEDGER_VERSION, "sample_id": report["sample_id"], "plan_sha256": report["plan_sha256"], "algorithm": report["algorithm"],
              "items": rows, **_summaries(rows)}
    validate_ledger(ledger, report)
    return ledger


_ITEM_KEYS = ("order_uid", "stratum", "rank_in_stratum", "role", "reason", "replaced_by", "replaces")


def validate_ledger(ledger: dict, report: dict) -> dict:
    """The one check every consumer of a ledger uses. Raises PlanError on any contradiction; otherwise returns the figures DERIVED from
    the item records (`active` as a set, `counts`, `by_stratum`, `unreplaced_primaries`, `items`), which consumers use instead of the
    ledger's cached copies. It checks that: the report is self-consistent; the ledger names this draw; every drawn order appears once
    with its stratum and rank exactly as drawn (hash of the selection), primaries and reserves per stratum equal the report's; roles and
    replacement links are what the draw order and the unusable set imply (so an unused reserve cannot be 'activated', and an activation
    needs the replaced primary); and every cached active set and count equals the derived one."""
    verify_report(report)
    if ledger.get("ledger_version") != LEDGER_VERSION:
        raise PlanError(f"the ledger is not a {LEDGER_VERSION} ledger")
    if ledger.get("sample_id") != report["sample_id"] or ledger.get("plan_sha256") != report["plan_sha256"] or ledger.get("algorithm") != report["algorithm"]:
        raise PlanError("the ledger belongs to a different sample or plan")
    items = ledger.get("items")
    if not isinstance(items, list) or any(not isinstance(r, dict) or any(k not in r for k in _ITEM_KEYS) for r in items):
        raise PlanError("a ledger item lacks a required field")
    drawn = sum(v["primary"] + v["reserve"] for v in report["strata"].values())
    if len(items) != drawn or len({r["order_uid"] for r in items}) != len(items):
        raise PlanError("the ledger does not account for every drawn order exactly once")
    if any(r["role"] not in ROLES for r in items):
        raise PlanError("a ledger item has a role that is not one of " + ", ".join(ROLES))
    selected = [[r["order_uid"], r["stratum"], r["role"].startswith("reserve"), int(r["rank_in_stratum"])] for r in items]
    if _selected_sha256(selected) != report["selected_sha256"]:
        raise PlanError("the ledger's orders, strata, reserve flags or ranks differ from the draw")
    for stratum, entry in report["strata"].items():
        mine = [r for r in items if r["stratum"] == stratum]
        if sum(not r["role"].startswith("reserve") for r in mine) != entry["primary"] or sum(r["role"].startswith("reserve") for r in mine) != entry["reserve"]:
            raise PlanError(f"stratum {stratum}: primaries and reserves in the ledger differ from the draw")
    reasons = {r["order_uid"]: r["reason"] for r in items if r["role"] in UNUSABLE_ROLES}
    if any(not str(reason).strip() for reason in reasons.values()) or any(str(r["reason"]).strip() for r in items if r["role"] not in UNUSABLE_ROLES):
        raise PlanError("a reason is recorded exactly for the unusable items; an item's reason contradicts its role")
    sample = pd.DataFrame({"order_uid": [r["order_uid"] for r in items], "stratum": [r["stratum"] for r in items],
                           "is_reserve": [r["role"].startswith("reserve") for r in items], "rank_in_stratum": [int(r["rank_in_stratum"]) for r in items]})
    expected = {r["order_uid"]: r for r in _assign_roles(sample, reasons)}
    for r in items:
        want = expected[r["order_uid"]]
        if (r["role"], r["replaced_by"], r["replaces"]) != (want["role"], want["replaced_by"], want["replaces"]):
            raise PlanError(f"the role or replacement link of {r['order_uid']} contradicts the draw order and the unusable set "
                            f"(ledger: {r['role']}, derived: {want['role']})")
    derived = _summaries(list(expected.values()))
    if sorted(ledger.get("active", [])) != derived["active"]:
        raise PlanError("the active set is not the usable primaries plus the activated reserves (the cached active set contradicts the item records)")
    for name in ("counts", "by_stratum", "unreplaced_primaries"):
        if ledger.get(name) != derived[name]:
            raise PlanError(f"the cached {name} contradict the ledger's item records")
    return {"active": set(derived["active"]), "counts": derived["counts"], "by_stratum": derived["by_stratum"],
            "unreplaced_primaries": derived["unreplaced_primaries"], "items": list(expected.values())}


def reconcile_ledger(ledger: dict, report: dict) -> None:
    """Raise PlanError unless the ledger accounts for the draw exactly (see `validate_ledger`)."""
    validate_ledger(ledger, report)
