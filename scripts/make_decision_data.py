"""Write dist/decision_cases.csv for the Colab experiment (design spec 2026-10-17 section 2).

Five columns only: case_id, source_dataset, split, text (outcome-masked fact summary), label. Nothing else leaves the
repository. Upload the file to your own Colab session; never commit it.

  python scripts/make_decision_data.py [IN.csv [OUT.csv]]               validated: IN must be the target-status table
                                                                         (data/processed/unified_cases.targets_v2.csv); quarantined
                                                                         ILDC bail targets are left out and counted
  python scripts/make_decision_data.py --historical [IN.csv [OUT.csv]]   reproduces the earlier export (ILDC inferred targets included)

A policy file OUT.csv.policy.json (mode, counts, the CSV's SHA-256) is written beside the export; run_decision_experiment.py refuses a
CSV without a matching policy file unless it is told --historical.
"""
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.decision.data import build_experiment_frame, export_columns_only  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_IN = ROOT / "data" / "processed" / "unified_cases.targets_v2.csv"
HISTORICAL_IN = ROOT / "data" / "processed" / "unified_cases.csv"
DEFAULT_OUT = ROOT / "dist" / "decision_cases.csv"


def main(argv=None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    historical = "--historical" in args
    args = [a for a in args if a != "--historical"]
    mode = "historical" if historical else "validated"
    src = Path(args[0]) if args else (HISTORICAL_IN if historical else DEFAULT_IN)
    out = Path(args[1]) if len(args) > 1 else DEFAULT_OUT
    built = build_experiment_frame(pd.read_csv(src), mode=mode)
    frame = export_columns_only(built)
    out.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out, index=False, lineterminator="\n")
    policy = {**built.attrs["target_policy"], "csv_sha256": hashlib.sha256(out.read_bytes()).hexdigest()}
    out.with_name(out.name + ".policy.json").write_text(json.dumps(policy, indent=2), encoding="utf-8")
    sizes = frame["split"].value_counts().to_dict()
    print(f"Wrote {out} ({len(frame)} rows, splits {sizes}, sha256 {hashlib.sha256(out.read_bytes()).hexdigest()[:16]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
