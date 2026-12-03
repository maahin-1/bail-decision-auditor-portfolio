"""Gap sensitivity panel for the four courts (spec amendment 2026-11-06, step B). Post hoc and descriptive.

  python scripts/sensitivity_v2.py --features artifacts/awsdata/features_v2_validated4_ruleB.parquet --out artifacts/awsdata/sensitivity_v2

Runs the variants fixed in the amendment, once, with the frozen settings (min_cell 5, 2000 draws, seed 7), and writes
sensitivity.json (counts and rates only). No variant is chosen as the headline. The file names the features table it
was run on by hash, so the dashboard build can refuse a result that belongs to a different table (spec 2026-11-11).
Refuses to overwrite an existing sensitivity.json: a new run goes to a new directory.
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
from bail_auditor.awsdata.sensitivity import gap_variants  # noqa: E402
from bail_auditor.dashboard.release import sha256_file  # noqa: E402

RULE_REGION = "Jharkhand"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--policy", choices=sorted(POLICIES), default=SCREENED, help="inclusion policy for cancellation status (spec 2026-11-12, D)")
    args = parser.parse_args(argv)
    if (args.out / "sensitivity.json").exists():
        print(f"REFUSED: {args.out / 'sensitivity.json'} exists; write a new run to a new directory", file=sys.stderr)
        return 2
    cfg = AuditConfig(eligible_sources=("aws_hc",))
    features = pd.read_parquet(args.features)
    ordered = features.sort_values(["court", "decided", "cnr"], kind="stable").reset_index(drop=True)   # the order build_audit_frame_v2 uses
    frame = build_audit_frame_v2(features)
    frame["rule_recovered"] = ordered["rule_recovered"].fillna(False).astype(bool).to_numpy()
    eligible, population = eligible_orders(frame, args.policy)
    eligible["outcome_bin"] = (eligible["outcome"] == "bail_granted").astype(int)
    eligible["decision_year"] = eligible["decision_year"].astype(int)
    rows = gap_variants(eligible, n_boot=2000, seed=cfg.seed, rule_court=RULE_REGION)
    args.out.mkdir(parents=True, exist_ok=True)
    payload = {"features": args.features.name, "features_sha256": sha256_file(args.features), "n_eligible": int(len(eligible)), "population": population, "settings": {"min_cell": 5, "n_boot": 2000, "seed": cfg.seed},
               "variants": rows}
    (args.out / "sensitivity.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"{'id':10s} {'gap':>6s}  {'high':12s} {'low':12s} same_order strata")
    for r in rows:
        used = f"{r['strata_used']}/{r['strata_total']}" if r["strata_used"] is not None else "-"
        print(f"{r['id']:10s} {r['gap_points']:6.1f}  {r['highest']:12s} {r['lowest']:12s} {str(r['same_order_as_main']):10s} {used}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
