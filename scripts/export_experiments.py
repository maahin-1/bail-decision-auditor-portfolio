"""Export the retained development benchmark as a public-safe aggregate summary for the dashboard's /experiments page.

Reads the verified private evidence (artifacts/experiments: registry, run bundle), the committed protocol, the historical-run
specification and the text-ladder result; refuses, writing nothing, if any of it does not verify or if the document would carry anything
outside its allowlist. The output holds aggregates only: no record id, text, per-record prediction, fitted model or private path.

  python scripts/export_experiments.py                  # writes artifacts/experiments/experiments_public_v1.json
  python scripts/build_dashboard_data.py --experiments artifacts/experiments/experiments_public_v1.json
                                                        # the build embeds the file only when --experiments names it
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.dashboard.experiments import ExperimentsError, build_experiments, write_experiments  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--registry", default=str(ROOT / "artifacts" / "experiments" / "registry.json"))
    parser.add_argument("--protocol", default=str(ROOT / "experiments" / "dev_cv_bail1200_v1" / "protocol.json"))
    parser.add_argument("--historical", default=str(ROOT / "experiments" / "historical_runs_v1.json"))
    parser.add_argument("--ladder", default=str(ROOT / "artifacts" / "awsdata" / "ladder_v2.json"))
    parser.add_argument("--ladder-assessment", default=str(ROOT / "assessments" / "ladder_v2_assessment_v1.json"))
    parser.add_argument("--run-id", default=None, help="a registered run id (default: the latest development run)")
    parser.add_argument("--out", default=str(ROOT / "artifacts" / "experiments" / "experiments_public_v1.json"))
    args = parser.parse_args(argv)
    try:
        doc = build_experiments(args.registry, args.protocol, args.historical, args.ladder, args.ladder_assessment, ROOT, run_id=args.run_id)
    except (ExperimentsError, FileNotFoundError, KeyError, ValueError, OSError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    write_experiments(doc, args.out)
    print(json.dumps({"out": args.out, "experiments_id": doc["identity"]["experiments_id"], "run_id": doc["identity"]["run_id"],
                      "champion": doc["benchmark"]["selection"]["champion"], "models": len(doc["benchmark"]["models"]),
                      "historical_groups": len(doc["historical"])}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
