"""Run the local classifier ladder once on artifacts/awsdata/model_text_v2.parquet (post-hoc, labels unvalidated)."""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.ladder import run_ladder  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text", type=Path, default=ROOT / "artifacts" / "awsdata" / "model_text_v2.parquet")
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "awsdata" / "ladder_v2.json")
    args = parser.parse_args(argv)
    result = run_ladder(pd.read_parquet(args.text), n_boot=1000, seed=7)
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(result["n"], "test grant rate", round(result["test_grant_rate"], 3))
    for name, m in result["models"].items():
        print(f"{name:26s} macro_f1 {m['macro_f1']:.3f} brier {m['brier']:.3f} ece {m['ece']:.3f} acc {m['accuracy']:.3f}")
    print("C minus B", {k: {kk: round(vv, 4) for kk, vv in v.items()} for k, v in result["c_minus_b"].items()}, "bar_met", result["bar_met"])
    print("top granted terms", result["top_terms"]["granted"])
    print("top denied terms", result["top_terms"]["denied"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
