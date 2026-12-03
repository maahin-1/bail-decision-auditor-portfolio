"""Build the static reliability report from the saved Phase 3 artifacts.

Reads only artifacts/phase3 (after verifying its hashes) and writes reports/phase4. Runs no analysis.
Exit codes: 0 built, 2 integrity or guardrail failure.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.report.loader import IntegrityError, load_artifacts  # noqa: E402
from bail_auditor.report.render import OutputCheckError, build_report  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ARTIFACTS = str(ROOT / "artifacts" / "phase3")
DEFAULT_EXTERNAL = str(ROOT / "artifacts" / "ibps_replication")
DEFAULT_OUT = str(ROOT / "reports" / "phase4")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", default=DEFAULT_ARTIFACTS)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--external", default=None,
                        help="IBPS external-check artifacts; the default directory is used when it exists")
    parser.add_argument("--no-external", action="store_true", help="leave the external-check page out")
    args = parser.parse_args(argv)
    external = None if args.no_external else args.external
    if external is None and not args.no_external and (Path(DEFAULT_EXTERNAL) / "ibps_report.json").exists():
        external = DEFAULT_EXTERNAL
    try:
        manifest = build_report(load_artifacts(args.artifacts, external), args.out)
    except (IntegrityError, OutputCheckError, ValueError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"out": str(Path(args.out)), "pages": manifest["pages"], "build_id": manifest["build_id"],
                      "external_page": manifest["external_files_sha256"] is not None},
                     indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
