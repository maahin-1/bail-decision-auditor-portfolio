"""Jharkhand sample for the four-court comparison (spec amendment 2026-11-02, step d).

Draws up to 8,000 Jharkhand orders from those with a recorded granted/denied outcome or labelled granted by the adopted
"Bail" wording rule (seed 7), fetches the PDFs, reads the structured features with the same reader as every other court,
and writes artifacts/awsdata/features_v2_jharkhand_rr.parquet. No order text is stored.
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.pdfs import download_pdf  # noqa: E402
from bail_auditor.awsdata.readfeatures import read_features  # noqa: E402
from bail_auditor.awsdata.slim import pdf_key  # noqa: E402
from bail_auditor.awsdata.wordingrule import RULE_COURT, outcome_with_rule, rule_recovered  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=8000)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "awsdata" / "features_v2_jharkhand_rr.parquet")
    args = parser.parse_args(argv)
    table = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet")
    table = table[table["court"] == RULE_COURT].copy()
    table["mapped"] = outcome_with_rule(table)
    table["rule_recovered"] = rule_recovered(table)
    table = table[table["mapped"].isin(["granted", "denied"])]
    sample = table.sample(min(len(table), args.n), random_state=args.seed).reset_index(drop=True)
    sample["key"] = [pdf_key(y, c, b, p) for y, c, b, p in zip(sample.part_year, sample.court_code, sample.bench, sample.pdf_link)]
    pdf_dir = ROOT / "data" / "raw" / "aws_hc" / "pdf_sample"
    sample["path"] = [str(pdf_dir / Path(k).name) for k in sample["key"]]
    todo = [(k, Path(p)) for k, p in zip(sample["key"], sample["path"]) if not Path(p).exists()]
    print(f"sampled {len(sample):,} of {len(table):,} (rule-recovered in sample: {int(sample['rule_recovered'].sum()):,}); "
          f"{len(todo):,} PDFs to download...", flush=True)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda kv: download_pdf(*kv), todo))
    sample = sample[[Path(p).exists() for p in sample["path"]]].reset_index(drop=True)
    print(f"{len(sample):,} PDFs on disk; reading...", flush=True)
    with ProcessPoolExecutor(6) as pool:
        feats = list(pool.map(read_features, zip(sample["path"], sample["decided"]), chunksize=20))
    out = pd.concat([sample[["cnr", "court", "bench", "year", "mapped", "bail_type", "decided", "rule_recovered"]], pd.DataFrame(feats)], axis=1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(args.out, index=False)
    print("failed to read:", int(out["failed"].sum()), "with sections:", int((out["sections"] != "").sum()),
          "rule-recovered kept:", int(out["rule_recovered"].sum()), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
