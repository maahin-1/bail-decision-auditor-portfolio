"""A SYNTHETIC end-to-end run of the benchmark workflow: build an invented table, run grouped cross-validation of the three fixed models, select a
provisional champion, refit, save every pipeline, reload each one and replay its recorded batch. Needs no private file and no network.

  python scripts/run_synthetic_demo.py                     # writes under artifacts/synthetic_demo/ (ignored by git)

THE DATA ARE INVENTED. The scores this prints describe the invented table only. They say nothing about real bail orders, real accuracy, or the real
benchmark, and must never be quoted as results of this project. The point is the engineering: the same code, protocol and verification that the real
run uses, exercised on data that anyone can regenerate. The real-data run needs the private target-status table (see docs/REPRODUCE.md, path b).
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))          # the synthetic table builder lives with the tests

import pandas as pd  # noqa: E402

from bail_auditor.modeling.devcv.workflow import run_benchmark, verify_run  # noqa: E402
from frames import build_target_status_table  # noqa: E402

PROTOCOL = ROOT / "experiments" / "dev_cv_bail1200_v1" / "protocol.json"
MARKER = ".synthetic_demo"
BANNER ="SYNTHETIC DATA: invented text and labels. These scores describe the invented table only and say nothing about real orders."


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(ROOT / "artifacts" / "synthetic_demo"))
    parser.add_argument("--rows", type=int, default=110, help="invented Bail1200-like rows (default 110)")
    args = parser.parse_args(argv)
    out = Path(args.out)
    if out.exists() and any(out.iterdir()) and not (out / MARKER).is_file():
        print(f"REFUSED: {out} is not empty and was not made by this demo; choose an empty or new folder with --out.", file=sys.stderr)
        return 2
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    (out / MARKER).write_text("made by scripts/run_synthetic_demo.py; safe to delete and recreate\n", encoding="utf-8")
    table = out / "synthetic_target_status.csv"
    build_target_status_table(n_bail=args.rows, n_ildc=9, repeated_pairs=3, conflicting_pairs=1).to_csv(table, index=False)
    raw = out / "synthetic_raw.csv"
    pd.DataFrame({"case_id": range(args.rows), "case_title": [f"Title {i // 2}" for i in range(args.rows)],
                  "accused_name": [f"Name {i // 3}" for i in range(args.rows)]}).to_csv(raw, index=False)
    print(BANNER)
    run_benchmark(PROTOCOL, table, out / "runs", repo_root=ROOT, raw_table_path=raw, allow_uncommitted_protocol=True, run_id="synthetic")
    run_dir = next((out / "runs" / "dev_cv_bail1200_v1").iterdir())
    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    selection = json.loads((run_dir / "selection.json").read_text(encoding="utf-8"))
    report = verify_run(run_dir, registry_path=out / "runs" / "registry.json")
    for model_id, entry in metrics["models"].items():
        print(f"  {model_id:28s} mean fold macro-F1 {entry['aggregate']['macro_f1']['mean']:.3f}  combined accuracy {entry['pooled']['accuracy']:.3f}   [synthetic]")
    print(f"  provisional champion on the invented table: {selection['champion']}")
    print(f"  saved pipelines reloaded and replayed: {'yes' if report['all_checks_passed'] else 'NO'}   (fold pipelines checked: {len(report['fold_pipeline_reload']['items'])})")
    print(BANNER)
    print(f"  evidence bundle (invented data): {run_dir}")
    return 0 if report["all_checks_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
