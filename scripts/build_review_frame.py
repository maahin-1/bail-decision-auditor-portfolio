"""Build the sampling frame for the proceeding-type review and its coverage manifest (Phase 1, item 2).

  python scripts/build_review_frame.py                     # four-court source population (the headline's source table)
  python scripts/build_review_frame.py --features artifacts/awsdata/features_v2_validated4_parser2_status1_ruleB.parquet \\
      --compare eight_court_old_frame=artifacts/awsdata/features_v2_validated8_parser2_status1_ruleB.parquet \\
      --recorded artifacts/awsdata/standardized_v2_validated4_parser2_status1_ruleB/standardized.json

Writes frame.parquet (private: order identities, no order text) and manifest.json under --out, which must not exist yet. Nothing is
overwritten, no sample is drawn, no plan is frozen and no label is made. The counts in the manifest are recomputed from the table;
the recorded population (if given) is compared with them and any difference is reported, not used as truth.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.awsdata.inclusion import POLICIES, SCREENED  # noqa: E402
from bail_auditor.awsdata.review_frame import build_review_frame  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FEATURES = ROOT / "artifacts" / "awsdata" / "features_v2_validated4_parser2_status1_ruleB.parquet"
DEFAULT_COMPARE = {"eight_court_earlier_frame": ROOT / "artifacts" / "awsdata" / "features_v2_validated8_parser2_status1_ruleB.parquet"}
DEFAULT_RECORDED = ROOT / "artifacts" / "awsdata" / "standardized_v2_validated4_parser2_status1_ruleB" / "standardized.json"
DEFAULT_OUT = ROOT / "artifacts" / "review" / "frames" / "review_frame_four_court_v2"       # v1 stays beside it as history


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--features", type=Path, default=DEFAULT_FEATURES)
    parser.add_argument("--compare", action="append", default=None, metavar="NAME=PATH", help="another features table to flag membership against (repeatable)")
    parser.add_argument("--recorded", type=Path, default=DEFAULT_RECORDED, help="standardized.json whose population record is compared with the recomputation")
    parser.add_argument("--policy", choices=sorted(POLICIES), default=SCREENED)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    if args.out.exists():
        print(f"REFUSED: {args.out} exists; frames are never overwritten (choose a new --out)", file=sys.stderr)
        return 2
    compare = DEFAULT_COMPARE if args.compare is None else {name: Path(path) for name, path in (item.split("=", 1) for item in args.compare)}
    comparison = {name: pd.read_parquet(path) for name, path in compare.items() if path.exists()}
    recorded = None
    if args.recorded and Path(args.recorded).exists():
        recorded = json.loads(Path(args.recorded).read_text(encoding="utf-8")).get("population")
    features = pd.read_parquet(args.features)
    inputs = {name: {"file": compare[name].name, "file_sha256": _sha256(compare[name])} for name in comparison}
    frame, manifest = build_review_frame(features, source_label=args.features.name, policy=args.policy, source_bytes_sha256=_sha256(args.features),
                                         comparison_domains=comparison, comparison_inputs=inputs, recorded_population=recorded)
    args.out.mkdir(parents=True)
    frame.to_parquet(args.out / "frame.parquet", index=False)
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    rec = manifest["reconciliation_with_recorded_population"]
    print(f"frame {len(frame)} orders, headline {manifest['membership_counts']['in_headline']}, "
          f"reconciles with recorded population: {None if rec is None else rec['agrees']}; manifest {manifest['manifest_sha256'][:16]}")
    for name, cmp in manifest["comparison_domains"].items():
        print(f"  vs {name}: source orders not in it {cmp['source_population_not_in_it']}, headline orders not in it {cmp['headline_not_in_it']}, "
              f"it not in source {cmp['it_not_in_source_population']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
