"""Court-level audit of the third-party IBPS copy (design spec 2026-10-13). Separate from Phase 3.

Frozen settings only (no overrides). Reads data/raw/ibps/full_dataset.json, writes aggregates to
artifacts/ibps_replication/. Never refuses silently: a missing input or an empty eligible set is an error.
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.ibps.audit import IbpsConfig, run_ibps_audit  # noqa: E402
from bail_auditor.ibps.prepare import load_ibps  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_IN = ROOT / "data" / "raw" / "ibps" / "full_dataset.json"
DEFAULT_OUT = ROOT / "artifacts" / "ibps_replication"


def main(argv=None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    src = Path(args[0]) if args else DEFAULT_IN
    out = Path(args[1]) if len(args) > 1 else DEFAULT_OUT
    if out.resolve() == (ROOT / "artifacts" / "phase3").resolve():
        print("REFUSED: never write into the Phase 3 artifacts", file=sys.stderr)
        return 2
    raw = load_ibps(src)
    report = run_ibps_audit(raw, IbpsConfig(), out, data_sha256=hashlib.sha256(src.read_bytes()).hexdigest())
    print(json.dumps({
        "eligible": report["counts"]["eligible"], "robust": report["findings"]["robust"],
        "below_minimum_gap": report["findings"]["below minimum gap"], "sensitive": report["findings"]["sensitive"],
        "headline": report["findings"]["headline"], "label_audit": report["label_audit"]["reason"],
        "peeling_converged": report["peeling_converged"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
