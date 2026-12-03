"""Post-hoc, descriptive: court grant rates standardised for crime category and bail type (plan section
"Standardised court comparison"). Outcome labels unvalidated. No outlier claims.
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.audit.config import AuditConfig  # noqa: E402
from bail_auditor.awsdata.auditframe import build_audit_frame_v2  # noqa: E402
from bail_auditor.awsdata.inclusion import POLICIES, SCREENED, eligible_orders  # noqa: E402
from bail_auditor.awsdata.labelshare import labelled_share  # noqa: E402
from bail_auditor.awsdata.standardize import cluster_intervals, standardized_rates  # noqa: E402

CAVEATS_EIGHT_COURTS = [
    "Post-hoc and descriptive. Outcome labels come from a court-typed field and have not been hand-checked.",
    "Each court contributes at most 8,000 sampled orders. Orissa, Gauhati and Himachal Pradesh have a small share of orders with an explicit outcome and may not represent their court.",
    "Only orders naming an IPC, NDPS or POCSO offence section are included. Rajasthan is excluded because its bail case type cannot be split into regular and anticipatory.",
    "Cancellation petitions are assumed absent from the bail-application case types; this was not verified.",
    "Differences are associations across decided orders. They are not causes and say nothing about any pending or individual matter.",
]

CAVEATS_VALIDATED3 = [
    "Post hoc and descriptive. Outcome labels were read by two model readers on a class-balanced sample of 60 granted and 60 denied orders per court; no human has read these orders. Status: model-validated (owner-delegated).",
    "Only Allahabad, Kerala and Uttarakhand are included. No other court has been checked.",
    "Each court contributes at most 8,000 sampled orders, and only those with an explicit granted or denied outcome (72 to 83% of its orders). The unlabelled orders are not represented, so the result may not describe the whole court.",
    "Only orders naming an IPC, NDPS or POCSO offence section are included.",
    "Kerala files regular and anticipatory bail under one case type, so its bail type comes from the order text with a rule checked on three other courts. If that rule misses anticipatory orders, Kerala's regular rate is understated; the strict rule shows the other end.",
    "The main interval treats orders as independent draws. The year-resampled interval lets whole decision years vary and is wider; with four to six years per court it is indicative only, and years are not evenly covered across courts.",
    "Cancellation petitions are assumed absent from the bail-application case types; this was not verified.",
    "Differences are associations across decided orders. They are not causes and say nothing about any pending or individual matter.",
]
CAVEATS_VALIDATED8 = [
    "Post hoc and descriptive. Outcome labels were read by two model readers on a class-balanced sample of 60 granted and 60 denied orders per court; no human has read these orders. Status: model-validated (owner-delegated).",
    "Eight courts are included. Rajasthan is left out because its case type cannot be split into regular and anticipatory bail and its labels were not checked.",
    "Each court contributes at most 8,000 sampled orders, and only those with an explicit granted or denied outcome. That is 14% of orders in Gauhati, 22% in Orissa, 28% in Himachal Pradesh, 44% in Bombay and Jharkhand, and 72 to 83% in the other three. The unlabelled orders are not represented, so for the courts with a small labelled share the result may not describe the whole court.",
    "Only orders naming an IPC, NDPS or POCSO offence section are included.",
    "Kerala and Himachal Pradesh file regular and anticipatory bail under one case type, so their bail type comes from the order text with a rule checked on three other courts. If that rule misses anticipatory orders, their regular rates are understated; the strict rule shows the other end.",
    "The main interval treats orders as independent draws. The year-resampled interval lets whole decision years vary and is wider; with four to six years per court it is indicative only, and years are not evenly covered across courts.",
    "Cancellation petitions are assumed absent from the bail-application case types; this was not verified.",
    "Differences are associations across decided orders. They are not causes and say nothing about any pending or individual matter.",
]
CAVEATS_VALIDATED4 = [
    "Post hoc and descriptive. Outcome labels were read by two model readers on a class-balanced sample of 60 granted and 60 denied orders per court; no human has read these orders. Status: model-validated (owner-delegated).",
    "Jharkhand's orders with the disposal wording \"Bail\" (about half of its orders) are labelled granted by a group-level rule. The rule held on a fresh random sample of 150 such orders (all read as granted, second reader 20 of 20); no individual order was read to label it. Status: rule-recovered, model-validated (owner-delegated). If the wording does not mean the same in every year, Jharkhand's rate is overstated.",
    "Four courts are included: Allahabad, Kerala, Uttarakhand and Jharkhand. In each, 72% or more of regular and anticipatory bail orders carry a recorded or rule-recovered outcome. The remaining orders (withdrawn, closed and other wordings) are not represented.",
    "Each court contributes at most 8,000 sampled orders. Only orders naming an IPC, NDPS or POCSO offence section are included.",
    "The offense-section filter keeps 45% to 82% of each court's sampled orders. Among the four courts it moves the crude grant rate by at most 2.5 points compared with all sampled orders; a court where it moved the rate by much more would not be comparable (Rajasthan, 14.6 points, is therefore left out).",
    "Kerala files regular and anticipatory bail under one case type, so its bail type comes from the order text with a rule checked on three other courts. If that rule misses anticipatory orders, Kerala's regular rate is understated; the strict rule shows the other end.",
    "The main interval treats orders as independent draws. The year-resampled interval lets whole decision years vary and is wider; with five or six years per court it is indicative only, and years are not evenly covered across courts.",
    "Cancellation petitions are assumed absent from the bail-application case types; this was not verified.",
    "Differences are associations across decided orders. They are not causes and say nothing about any pending or individual matter.",
]
CAVEATS_VALIDATED5 = CAVEATS_VALIDATED4[:2] + [
    "Five courts are included: Allahabad, Kerala, Uttarakhand, Jharkhand and Rajasthan. In each, 72% or more of orders carry a recorded or rule-recovered outcome (Rajasthan 96%). The remaining orders (withdrawn, closed and other wordings) are not represented.",
    "Rajasthan files regular and anticipatory bail under one case type, so its bail type comes from the order text, as for Kerala. About a quarter of its orders carry neither bail-type marker: the strict rule drops them, the lenient rule calls them regular. If anticipatory orders word the section differently, Rajasthan's regular rate is understated; the strict reading shows the other end.",
] + CAVEATS_VALIDATED4[3:4] + CAVEATS_VALIDATED4[5:]
CANCEL_OLD = "Cancellation petitions are assumed absent from the bail-application case types; this was not verified."
CANCELLATION_CAVEAT = (
    "Cancellation status: each order's heading (the first 1,500 characters of page 1) was checked for a bail-cancellation cue, and the "
    "result is rule-based, not validated by a human reader. An order whose heading could not be read has unknown status. Proceedings "
    "other than cancellation (modifying or extending interim bail, suspension of sentence, surrender, appeals) are not detected, so "
    "the population is not verified merits-only bail. Inclusion policy: ")
LEGACY_CAVEAT = "Cancellation petitions are assumed absent from the bail-application case types; this was not verified (historical assumption, no status was read)."
PROFILES = {"eight_courts": CAVEATS_EIGHT_COURTS, "validated3": CAVEATS_VALIDATED3, "validated8": CAVEATS_VALIDATED8,
            "validated4": CAVEATS_VALIDATED4, "validated5": CAVEATS_VALIDATED5}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=ROOT / "artifacts" / "awsdata" / "features_v2.parquet")
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "awsdata" / "standardized_v2")
    parser.add_argument("--tier-a", type=Path, default=ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet",
                        help="Tier A table, used only to count each court's share of orders with a recorded outcome")
    parser.add_argument("--profile", choices=sorted(PROFILES), default="eight_courts", help="which caveat text to write")
    parser.add_argument("--with-rule", action="store_true",
                        help="count Jharkhand orders labelled by the adopted 'Bail' wording rule in the labelled share (2026-11-02 amendment)")
    parser.add_argument("--text-typed-courts", nargs="*", default=[],
                        help="courts whose bail type is read from the text; all their orders count in the labelled share (Rajasthan)")
    parser.add_argument("--policy", choices=sorted(POLICIES), default=SCREENED, help="inclusion policy for cancellation status (spec 2026-11-12, D)")
    parser.add_argument("--legacy-assumed-false", action="store_true",
                        help="the features table has no cancellation_status (historical): assume every order is a merits application and label the result so")
    args = parser.parse_args(argv)
    if (args.out / "standardized.json").exists():
        print(f"REFUSED: {args.out / 'standardized.json'} exists; write a new run to a new directory", file=sys.stderr)
        return 2
    cfg = AuditConfig(eligible_sources=("aws_hc",))
    frame = build_audit_frame_v2(pd.read_parquet(args.features), legacy_assumed_false=args.legacy_assumed_false)
    eligible, population = eligible_orders(frame, SCREENED if args.legacy_assumed_false else args.policy)
    if args.legacy_assumed_false:
        population["policy"] = "legacy_assumed_false"
    caveats = [c.replace(CANCEL_OLD, LEGACY_CAVEAT) if args.legacy_assumed_false else c.replace(CANCEL_OLD, CANCELLATION_CAVEAT + POLICIES[args.policy])
               for c in PROFILES[args.profile]]
    eligible["outcome_bin"] = (eligible["outcome"] == "bail_granted").astype(int)
    result = standardized_rates(eligible, min_cell=cfg.min_group_cases, n_boot=2000, seed=cfg.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    result["table"].to_csv(args.out / "standardized.csv", index=False)
    cluster = cluster_intervals(eligible, n_boot=2000, seed=cfg.seed)
    cluster_table = cluster["table"].set_index("court")
    result["table"]["cluster_ci_low"] = result["table"]["court"].map(cluster_table["ci_low"])
    result["table"]["cluster_ci_high"] = result["table"]["court"].map(cluster_table["ci_high"])
    if args.tier_a.exists():
        share = labelled_share(pd.read_parquet(args.tier_a, columns=["court", "disposal_nature", "bail_type"]), with_rule=args.with_rule,
                               text_typed_courts=args.text_typed_courts)
        result["table"]["labelled_share"] = result["table"]["court"].map(share)
    result["table"].to_csv(args.out / "standardized.csv", index=False)
    payload = {**result, "table": result["table"].to_dict(orient="records"), "n_eligible": int(len(eligible)),
               "cluster": {"spread": cluster["spread"], "n_clusters": cluster["n_clusters"], "settings": cluster["settings"]},
               "caveats": caveats, "population": population}
    (args.out / "standardized.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    pd.set_option("display.width", 200)
    print(result["table"].round(3).to_string(index=False))
    print("year-resampled spread", {k: round(v, 3) for k, v in cluster["spread"].items()}, "clusters", cluster["n_clusters"])
    print("support", result["support"]["strata_used"], "of", result["support"]["strata_total"], "strata; spread", {k: round(v, 3) for k, v in result["spread"].items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
