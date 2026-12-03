"""POST HOC audit rerun without the agent-called wrong labels (separate from the pre-registered Phase 3 report).

Writes posthoc_agent_labels.json next to consistency_report.json; touches neither that file nor
posthoc_quality.json. Uses the frozen AuditConfig. One run; the rules are fixed before it.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.audit.config import AuditConfig  # noqa: E402
from bail_auditor.audit.quality import run_agent_label_check  # noqa: E402
from bail_auditor.audit.report import write_report_atomically  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PHASE3 = ROOT / "artifacts" / "phase3"


def main(argv=None) -> int:
    tests = pd.read_csv(PHASE3 / "region_tests.csv")
    main_run = {"statuses": dict(zip(tests["region"], tests["status"])),
                "flagged_main": tests.loc[tests["flagged"], "region"].tolist(),
                "robust": tests.loc[tests["status"] == "robust", "region"].tolist()}
    six = json.loads((PHASE3 / "posthoc_quality.json").read_text(encoding="utf-8"))["label_errors_excluded"]
    report = run_agent_label_check(pd.read_csv(ROOT / "data" / "processed" / "unified_cases.csv"), AuditConfig(),
                                   main_run, six)
    write_report_atomically(PHASE3 / "posthoc_agent_labels.json", report)
    print(json.dumps({k: report[k] for k in ("listed", "excluded", "listed_not_eligible",
                                             "against_main", "against_six_excluded")}, indent=2))
    print(json.dumps({k: report["run"][k] for k in ("flagged_main", "robust", "statuses")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
