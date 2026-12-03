"""The versioned validity assessment of the larger-data classifier ladder (spec 2026-11-11 step 3; package 2026-11-12).

  python scripts/assess_ladder_v2.py            # verify: rebuild from artifacts/awsdata/ladder_v2.json, compare with the package
  python scripts/assess_ladder_v2.py --write    # write assessments/ladder_v2_assessment_v1.json (first time; never overwrites)

The package assessments/ladder_v2_assessment_v1.json is committed, so a clean checkout has it. It names ladder_v2.json by SHA-256;
the dashboard build checks that hash, so a different ladder result is refused until it gets its own assessment version.
The result file itself is never changed. Verify mode proves the recipe (awsdata/assessments.py) reproduces the package.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import json  # noqa: E402

from bail_auditor.awsdata.assessments import ladder_assessment_v1, render, verify_package  # noqa: E402
from bail_auditor.awsdata.verdict import sha256_file  # noqa: E402

SOURCE = ROOT / "artifacts" / "awsdata" / "ladder_v2.json"
PACKAGE = ROOT / "assessments" / "ladder_v2_assessment_v1.json"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="write the package (refuses if it exists)")
    args = parser.parse_args(argv)
    if args.write:
        if PACKAGE.exists():
            print(f"REFUSED: {PACKAGE} exists; a revised assessment is a new version file", file=sys.stderr)
            return 2
        PACKAGE.parent.mkdir(exist_ok=True)
        PACKAGE.write_text(render(ladder_assessment_v1(json.loads(SOURCE.read_text(encoding="utf-8")), SOURCE.name, sha256_file(SOURCE))), encoding="utf-8")
        print(f"wrote {PACKAGE}")
        return 0
    if not SOURCE.exists():
        print(f"{SOURCE} is not available here; the package's source hash can only be checked by the dashboard build", file=sys.stderr)
        return 2
    problems = verify_package(PACKAGE, SOURCE)
    for problem in problems:
        print("PROBLEM:", problem, file=sys.stderr)
    print("package reproduces from the result" if not problems else "package does not match")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
