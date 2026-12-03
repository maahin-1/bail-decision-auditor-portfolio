"""The population a proceeding-type review samples from, with a manifest that says what it covers (Phase 1, item 2).

Why it exists. The first review frame was the eight-court features table (58,427 orders). The current headline is built from the
four-court table (31,970 source orders, 22,478 eligible). Jharkhand's two draws are different sets of orders, so 7,489 four-court
orders, 4,752 of them headline-eligible, were not in the review frame at all and a sample drawn from it could not speak for the
headline. This module makes the target explicit and checks it instead of trusting a count.

Target domain (declared, versioned). The sampling universe is the SOURCE POPULATION of the table the headline is built from: every
order in it, whatever its cancellation status (cue found, no cue found, unknown) and whatever else made it ineligible, because
measuring the cancellation screen in both directions needs orders on both sides of it. Domains are recorded as membership flags
on each order:
  * `in_source_population`   every order of the table (the sampling universe);
  * `in_headline`            eligible under the named inclusion policy (what the headline counts), recomputed here, not copied;
  * `in_<other>`             optional comparison domains, for example the older eight-court table, by identity (`order_uid`).
An order the review cannot read (`extraction_status` not `parsed` or `readable_no_section`) stays in the frame with
`sampling_exclusion_reason` set, so its population mass is reported and the claim is limited accordingly; it is never dropped.

Nothing here approves a protocol or draws a sample. The human plan stays unfrozen.
"""
import hashlib
import json

import pandas as pd

from .auditframe import build_audit_frame_v2
from .identity import add_order_uid, legacy_case_id_map
from .inclusion import POLICIES, SCREENED, eligible_orders
from .sampling import BOUND_FLAGS, BOUND_MEASURED

# v2 binds the whole relevant content to the manifest digest: the measurements a scorer compares against, the domain-membership flags
# (in_source_population, in_headline, in_<comparison>) and the sampling-exclusion reason. v1 hashed the measurements only, so a flipped
# in_headline or a changed exclusion reason passed verification; a v1 manifest is therefore refused for new work (its files stay as they
# are, as history) and a v2 frame is written beside it.
FRAME_VERSION = "review_frame_v2"
LEGACY_FRAME_VERSIONS = ("review_frame_v1",)
MEASURED = list(BOUND_MEASURED)
READABLE = ("parsed", "readable_no_section")
CLAIM_LIMIT = ("Statements from a review of this frame cover the source population of the named table. They do not cover orders outside it, "
               "orders the review could not read (listed with their population count), or any court not in the table.")


class CoverageError(Exception):
    """A declared target domain has orders the frame does not contain, or the frame is not what it says it is."""


def _sha256_rows(frame: pd.DataFrame, columns: list[str]) -> str:
    ordered = frame.sort_values("order_uid", kind="stable")
    csv = ordered[columns].astype(str).to_csv(index=False, lineterminator="\n")
    return hashlib.sha256(csv.encode("utf-8")).hexdigest()


def uid_hash(uids) -> str:
    """Hash of a set of order identities (order-independent)."""
    return hashlib.sha256("\n".join(sorted(set(uids))).encode("utf-8")).hexdigest()


def anti_join(target_uids, frame_uids) -> dict:
    """Which target orders the frame lacks, and which frame orders are outside the target. Both are sets of order_uid."""
    target, frame = set(target_uids), set(frame_uids)
    missing, extra = target - frame, frame - target
    return {"target": len(target), "frame": len(frame), "target_not_in_frame": len(missing), "frame_not_in_target": len(extra),
            "covered": not missing, "missing_uids_sample": sorted(missing)[:5]}


def headline_uids(features: pd.DataFrame, policy: str = SCREENED) -> tuple[set, dict]:
    """The order_uids the headline counts, recomputed from the table under the inclusion policy, and the population record.

    The audit frame numbers orders after the same stable sort that `legacy_case_id_map` repeats, so the eligible case_ids map back to
    identities by that map; nothing is matched by position or by a copied count."""
    frame = build_audit_frame_v2(features)
    eligible, record = eligible_orders(frame, policy)
    mapping = legacy_case_id_map(features).set_index("legacy_case_id")["order_uid"]
    return set(mapping.loc[eligible["case_id"]]), record


def manifest_digest(manifest: dict) -> str:
    """The manifest's own SHA-256 (over everything but the digest field itself)."""
    return hashlib.sha256(json.dumps({k: v for k, v in manifest.items() if k != "manifest_sha256"}, sort_keys=True,
                                     separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


def derived_summary(frame: pd.DataFrame, comparison_names) -> dict:
    """Every summary figure of the manifest that can be recomputed from the frame itself. The builder writes these and the verifier
    recomputes them, so a manifest cannot carry a count the frame does not support."""
    unreadable = ~frame["extraction_status"].isin(READABLE)
    strata = frame.groupby(["court", "cancellation_status"]).size()
    return {
        "source_orders": int(len(frame)), "headline_orders": int(frame["in_headline"].sum()),
        "membership_counts": {"in_headline": int(frame["in_headline"].sum()), "source_population_only": int((~frame["in_headline"]).sum())},
        "cancellation_status_counts": {str(k): int(v) for k, v in frame["cancellation_status"].value_counts().items()},
        "headline_by_cancellation_status": {str(k): int(v) for k, v in frame.loc[frame["in_headline"], "cancellation_status"].value_counts().items()},
        "strata_court_by_status": {f"{c}|{s}": int(n) for (c, s), n in strata.items()},
        "sampling_exclusions_orders": int(unreadable.sum()),
        "sampling_exclusions_by_reason": {str(k): int(v) for k, v in frame.loc[unreadable, "sampling_exclusion_reason"].value_counts().items()},
        "comparison": {name: {"source_population_not_in_it": int((~frame[f"in_{name}"]).sum()),
                              "headline_not_in_it": int((frame["in_headline"] & ~frame[f"in_{name}"]).sum())} for name in comparison_names}}


def build_review_frame(features: pd.DataFrame, *, source_label: str, policy: str = SCREENED, source_bytes_sha256: str | None = None,
                       comparison_domains: dict[str, pd.DataFrame] | None = None, comparison_inputs: dict | None = None,
                       recorded_population: dict | None = None) -> tuple[pd.DataFrame, dict]:
    """(frame, manifest). `features` is the headline's source table with cancellation_status. `comparison_domains` maps a name to
    another features table, joined by order_uid, to flag membership and to report the differences (for example the older frame);
    `comparison_inputs` (name to file facts) is recorded inside the digest. `recorded_population` is the population record a
    published result stored (its `eligible` and `orders_in_frame`); it is compared with the recomputation and any difference is
    reported, never copied or used as truth. The manifest digest covers every field, and `bound_content` hashes the measurements,
    the membership flags and the sampling-exclusion reason together."""
    if policy not in POLICIES:
        raise ValueError(f"unknown inclusion policy {policy!r}")
    if "cancellation_status" not in features.columns or "extraction_status" not in features.columns:
        raise CoverageError("the table lacks cancellation_status or extraction_status; it is not a parser2+status table")
    table = add_order_uid(features).reset_index(drop=True)
    in_headline_uids, record = headline_uids(features, policy)
    frame = table[["order_uid"] + [c for c in MEASURED if c in table.columns]].copy()
    frame["in_source_population"] = True
    frame["in_headline"] = frame["order_uid"].isin(in_headline_uids)
    frame["sampling_exclusion_reason"] = ""
    unreadable = ~frame["extraction_status"].isin(READABLE)
    frame.loc[unreadable, "sampling_exclusion_reason"] = "file_not_readable:" + frame.loc[unreadable, "extraction_status"].astype(str)
    comparisons = {}
    for name, other in (comparison_domains or {}).items():
        other_uids = set(add_order_uid(other)["order_uid"])
        frame[f"in_{name}"] = frame["order_uid"].isin(other_uids)
        comparisons[name] = {
            "orders": len(other_uids),
            "source_population_not_in_it": int((~frame[f"in_{name}"]).sum()),
            "headline_not_in_it": int((frame["in_headline"] & ~frame[f"in_{name}"]).sum()),
            "it_not_in_source_population": len(other_uids - set(frame["order_uid"])),
            "uid_hash": uid_hash(other_uids)}
    coverage_headline = anti_join(in_headline_uids, frame["order_uid"])
    coverage_source = anti_join(table["order_uid"], frame["order_uid"])
    if not (coverage_headline["covered"] and coverage_source["covered"]):
        raise CoverageError(f"the review frame does not cover its own target domains: {coverage_headline}, {coverage_source}")
    reconciliation = None
    if recorded_population is not None:
        reconciliation = {
            "recorded_orders_in_frame": recorded_population.get("orders_in_frame"), "recomputed_orders_in_frame": record["orders_in_frame"],
            "recorded_eligible": recorded_population.get("eligible"), "recomputed_eligible": record["eligible"],
            "agrees": (recorded_population.get("orders_in_frame") == record["orders_in_frame"] and recorded_population.get("eligible") == record["eligible"])}
    summary = derived_summary(frame, comparisons)
    bound = [c for c in MEASURED if c in frame.columns] + list(BOUND_FLAGS) + [f"in_{name}" for name in comparisons]
    manifest = {
        "frame_version": FRAME_VERSION,
        "source": {"label": source_label, "rows": int(len(table)), "file_sha256": source_bytes_sha256},
        "policy": {"inclusion_policy": policy, "description": POLICIES[policy], "population_record": record},
        "identity": {"keys": ["cnr", "decided", "bench"], "order_uid_hash": uid_hash(frame["order_uid"]), "unique": True},
        "bound_content": {"columns": bound, "sha256": _sha256_rows(frame, bound),
                          "covers": "the measurements a scorer compares against, the domain-membership flags and the sampling-exclusion reason"},
        "target_domains": {
            "source_population": {"definition": "every order in the source table, any cancellation status or eligibility; the sampling universe",
                                  "orders": summary["source_orders"], "anti_join": coverage_source},
            "headline": {"definition": f"orders eligible under {policy} when the audit frame is rebuilt from the source table",
                         "orders": summary["headline_orders"], "anti_join": coverage_headline}},
        "comparison_domains": comparisons,
        "comparison_inputs": comparison_inputs or {},
        "membership_counts": summary["membership_counts"],
        "cancellation_status_counts": summary["cancellation_status_counts"],
        "headline_by_cancellation_status": summary["headline_by_cancellation_status"],
        "strata_court_by_status": summary["strata_court_by_status"],
        "sampling_exclusions": {"orders": summary["sampling_exclusions_orders"], "by_reason": summary["sampling_exclusions_by_reason"],
                                "note": "kept in the frame with their population count; a sample can draw only readable orders, so claims are limited to them or must state the assumption"},
        "reconciliation_with_recorded_population": reconciliation,
        "claim_limit": CLAIM_LIMIT,
        "human_plan": "unfrozen; building this frame does not approve any protocol, fix a sample size or label an order",
    }
    manifest["manifest_sha256"] = manifest_digest(manifest)
    return frame, manifest


def verify_frame_matches_manifest(frame: pd.DataFrame, manifest: dict) -> None:
    """Refuse a frame that is not what its manifest says. Checks: the manifest's own digest (an edited manifest); the frame's order
    identities; the hash of the bound content, which covers the measurements, the membership flags and the sampling-exclusion reason
    (so a flipped in_headline or a changed measurement with the same order_uids is caught); every summary count the manifest states,
    recomputed from the frame; and the frame's internal consistency (a headline order is a source order, an unreadable order carries a
    reason). A v1 manifest is refused: it did not bind the flags."""
    version = manifest.get("frame_version")
    if version in LEGACY_FRAME_VERSIONS:
        raise CoverageError(f"the manifest is a {version} manifest, which did not bind membership flags or sampling exclusions; "
                            f"build a {FRAME_VERSION} frame beside it (the {version} files stay as history)")
    if version != FRAME_VERSION:
        raise CoverageError(f"the manifest is not a {FRAME_VERSION} manifest")
    if manifest.get("manifest_sha256") != manifest_digest(manifest):
        raise CoverageError("the manifest's digest does not match its content; the manifest was edited")
    columns = manifest["bound_content"]["columns"]
    missing = [c for c in ["order_uid"] + columns if c not in frame.columns]
    if missing:
        raise CoverageError(f"the frame lacks the manifest's columns {missing}")
    if len(frame) != manifest["source"]["rows"] or uid_hash(frame["order_uid"]) != manifest["identity"]["order_uid_hash"] or frame["order_uid"].duplicated().any():
        raise CoverageError("the frame's order identities differ from its manifest")
    if _sha256_rows(frame, columns) != manifest["bound_content"]["sha256"]:
        raise CoverageError("the frame's bound content differs from its manifest (same identities, changed measurements, flags or exclusion reasons)")
    if not frame["in_source_population"].all() or (frame["in_headline"] & ~frame["in_source_population"]).any():
        raise CoverageError("the frame's membership flags are inconsistent (a headline order must be a source-population order)")
    if (frame["sampling_exclusion_reason"].astype(str) != "").tolist() != (~frame["extraction_status"].isin(READABLE)).tolist():
        raise CoverageError("the frame's sampling-exclusion reasons do not match its extraction statuses")
    names = list(manifest["comparison_domains"])
    now = derived_summary(frame, names)
    stated = {"source_orders": manifest["target_domains"]["source_population"]["orders"], "headline_orders": manifest["target_domains"]["headline"]["orders"],
              "membership_counts": manifest["membership_counts"], "cancellation_status_counts": manifest["cancellation_status_counts"],
              "headline_by_cancellation_status": manifest["headline_by_cancellation_status"], "strata_court_by_status": manifest["strata_court_by_status"],
              "sampling_exclusions_orders": manifest["sampling_exclusions"]["orders"], "sampling_exclusions_by_reason": manifest["sampling_exclusions"]["by_reason"],
              "comparison": {n: {k: manifest["comparison_domains"][n][k] for k in ("source_population_not_in_it", "headline_not_in_it")} for n in names}}
    for key, value in stated.items():
        if now[key] != value:
            raise CoverageError(f"the manifest's {key} ({value}) is not what the frame holds ({now[key]})")


def require_coverage(target_uids, frame_uids, *, what: str) -> dict:
    """The anti-join of a target domain against a candidate sampling frame. Raises CoverageError if the frame lacks any target order.

    This is the check the first review frame would have failed: the headline's orders against the eight-court table."""
    result = anti_join(target_uids, frame_uids)
    if not result["covered"]:
        raise CoverageError(f"{what}: {result['target_not_in_frame']} of {result['target']} target orders are not in the frame "
                            f"(for example {result['missing_uids_sample'][:3]}); a sample from it cannot speak for the target")
    return result
