import argparse
import dataclasses
import hashlib
import json
import logging
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.audit.config import AuditConfig  # noqa: E402
from bail_auditor.audit.pipeline import run_audit  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = str(ROOT / "artifacts" / "phase3")
DEFAULT_CSV = str(ROOT / "data" / "processed" / "unified_cases.csv")


def resolve_out_dir(out, overridden) -> str:
    """Config overrides (smoke runs) must never write into the real results directory."""
    if overridden and (out is None or Path(out).resolve() == Path(DEFAULT_OUT).resolve()):
        raise SystemExit("config overrides require an explicit --out other than " + DEFAULT_OUT)
    return out or DEFAULT_OUT


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Phase 3: region-level consistency audit (CPU only).")
    parser.add_argument("--csv", default=DEFAULT_CSV)
    parser.add_argument("--out", default=None)
    parser.add_argument("--n-perm", type=int, default=None, help="override (smoke runs only)")
    parser.add_argument("--power-trials", type=int, default=None, help="override (smoke runs only)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    cfg = AuditConfig()
    overrides = {k: v for k, v in (("n_perm", args.n_perm), ("power_trials", args.power_trials)) if v is not None}
    if overrides:
        cfg = dataclasses.replace(cfg, **overrides)
    out_dir = resolve_out_dir(args.out, bool(overrides))
    csv_path = Path(args.csv)
    report = run_audit(pd.read_csv(csv_path), cfg, out_dir, overridden=bool(overrides),
                       data_sha256=hashlib.sha256(csv_path.read_bytes()).hexdigest())
    power = report["power"]
    print(json.dumps({
        "robust": report["findings"]["robust"],
        "sensitive": report["findings"]["sensitive"],
        "untestable": report["findings"]["untestable"],
        "peeling_converged": report["peeling_converged"],
        "power": {d: {"main_power": v["main_power"], "robust_power": v["robust_power"]}
                  for d, v in power["drops"].items()},
        "null": power["null"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
