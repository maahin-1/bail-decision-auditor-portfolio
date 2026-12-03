"""Offline development/CV benchmark: run it, verify a finished bundle, inventory historical runs.

  run        fit and evaluate the protocol's fixed models in grouped folds, select a provisional champion, refit it, save every
             pipeline, reload and replay, and write a private evidence bundle under artifacts/experiments/
  verify     reload every saved pipeline from a bundle (checksum first) and reproduce its recorded batch output; offline, file to file
  inventory  state which historical runs have recoverable artifacts and which survive only as a documented summary

No command scores arbitrary text. The target-status table, the fitted models and the predictions are private and stay out of version
control (artifacts/ is ignored).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.modeling.devcv import inventory, workflow  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROTOCOL = "experiments/dev_cv_bail1200_v1/protocol.json"
DEFAULT_TABLE = "data/processed/unified_cases.targets_v2.csv"
DEFAULT_RAW = "data/raw/indian_bail_judgments.csv"
DEFAULT_OUT = "artifacts/experiments"


def _p(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def cmd_run(args) -> int:
    raw = _p(args.raw_table) if args.raw_table else None
    result = workflow.run_benchmark(_p(args.protocol), _p(args.table), _p(args.out), raw_table_path=raw,
                                    allow_uncommitted_protocol=args.allow_uncommitted_protocol, run_id=args.run_id)
    sel = result["selection"]
    print(json.dumps({"run_dir": result["run_dir"], "champion": sel["champion"], "reason": sel["reason"],
                      "rows_admitted": result["dataset"]["rows_admitted"],
                      "all_checks_passed": result["verification"]["fold_pipeline_reload"]["all_match"]
                      and result["verification"]["final_pipeline_replay"]["match"]}, indent=2))
    return 0


def cmd_verify(args) -> int:
    run_dir = _p(args.run_dir)
    registry = _p(args.registry) if args.registry else run_dir.parent.parent / "registry.json"
    result = workflow.verify_run(run_dir, registry_path=registry if registry.is_file() else None)
    summary = {"run_id": result["run_id"], "all_checks_passed": result["all_checks_passed"],
               "bundle_integrity": {k: v for k, v in result.get("bundle_integrity", {}).items()
                                    if k in ("ok", "files", "changed", "missing", "unexpected", "registry_anchor", "error")},
               "fold_pipelines_checked": result["fold_pipeline_reload"]["checked"], "fold_pipelines_match": result["fold_pipeline_reload"]["all_match"],
               "final_pipeline_replay_match": result["final_pipeline_replay"]["match"],
               "final_pipeline_replay_note": result["final_pipeline_replay"]["note"]}
    print(json.dumps(summary, indent=2))
    return 0 if result["all_checks_passed"] else 1


def cmd_inventory(args) -> int:
    record = inventory.build_inventory(_p(args.spec), ROOT)
    out = _p(args.out)
    inventory.write_inventory(record, out)
    print(json.dumps({"written": str(out), "states": record["summary"]}, indent=2))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the protocol and write a private bundle")
    run.add_argument("--protocol", default=DEFAULT_PROTOCOL)
    run.add_argument("--table", default=DEFAULT_TABLE, help="the target-status table (validated mode)")
    run.add_argument("--raw-table", default=DEFAULT_RAW, help="raw Bail1200 table, used only for a related-matter diagnostic; '' to skip")
    run.add_argument("--out", default=DEFAULT_OUT)
    run.add_argument("--run-id", default=None)
    run.add_argument("--allow-uncommitted-protocol", action="store_true",
                     help="testing only: the manifest records that the protocol was not committed unchanged")
    run.set_defaults(func=cmd_run)
    verify = sub.add_parser("verify", help="reload and replay a finished bundle")
    verify.add_argument("--run-dir", required=True)
    verify.add_argument("--registry", default=None, help="registry.json holding the bundle manifest hash (default: two levels above the run dir)")
    verify.set_defaults(func=cmd_verify)
    inv = sub.add_parser("inventory", help="inventory historical runs")
    inv.add_argument("--spec", default="experiments/historical_runs_v1.json")
    inv.add_argument("--out", default=f"{DEFAULT_OUT}/historical_inventory.json")
    inv.set_defaults(func=cmd_inventory)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
