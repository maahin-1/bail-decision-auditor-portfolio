"""POST HOC data-quality checks (separate from the pre-registered Phase 3 report).

Writes posthoc_quality.json next to consistency_report.json and never touches it.
Uses the frozen AuditConfig.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.audit.config import AuditConfig  # noqa: E402
from bail_auditor.audit.quality import run_quality_checks, write_quality_outputs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    report = run_quality_checks(pd.read_csv(ROOT / "data" / "processed" / "unified_cases.csv"), AuditConfig())
    write_quality_outputs(report, ROOT / "artifacts" / "phase3")
    print(json.dumps({k: {"robust": v["robust"], "flagged_main": v["flagged_main"]}
                      for k, v in report.items() if k != "label"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
