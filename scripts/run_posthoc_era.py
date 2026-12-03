"""POST HOC decision-era sensitivity analysis (separate from the pre-registered Phase 3 report).

Writes posthoc_era.json / posthoc_era_tests.csv next to consistency_report.json and never
touches it. Uses the frozen AuditConfig.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.audit.config import AuditConfig  # noqa: E402
from bail_auditor.audit.posthoc import run_era_analysis, write_era_outputs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    csv = ROOT / "data" / "processed" / "unified_cases.csv"
    out = ROOT / "artifacts" / "phase3"
    report = run_era_analysis(pd.read_csv(csv), AuditConfig())
    write_era_outputs(report, out)
    print(json.dumps({"label": report["label"], "flagged_regions": report["flagged_regions"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
