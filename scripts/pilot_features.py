"""Crime-type pilot: download a random sample of labelled Tier A orders and measure how often offence
sections and custody can be read from the order text.

Writes per-order structured features (Act:section pairs, custody days, text length) to
artifacts/awsdata/pilot_features.parquet. No order text is stored. Prints coverage per court as counts.
Coverage is reported, not gated (plan Task 7).
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.outcome import map_outcome  # noqa: E402
from bail_auditor.awsdata.pdfs import download_pdf  # noqa: E402
from bail_auditor.awsdata.readfeatures import read_features  # noqa: E402
from bail_auditor.awsdata.slim import pdf_key  # noqa: E402

COURTS = ["Allahabad High Court", "High Court Of Rajasthan", "High Court of Kerala", "High Court of Uttarakhand",
          "High Court of Jharkhand", "Bombay High Court", "Orissa High Court", "Gauhati High Court",
          "High Court of Himachal Pradesh"]

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-court", type=int, default=560)
    parser.add_argument("--seed", type=int, default=20261019)
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "awsdata" / "pilot_features.parquet")
    args = parser.parse_args(argv)
    table = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet")
    table["mapped"] = table["disposal_nature"].map(map_outcome)
    table = table[table["mapped"].isin(["granted", "denied"]) & table["court"].isin(COURTS)]
    sample = pd.concat([g.sample(min(len(g), args.per_court), random_state=args.seed) for _, g in table.groupby("court")],
                       ignore_index=True)
    sample["key"] = [pdf_key(y, c, b, p) for y, c, b, p in zip(sample.part_year, sample.court_code, sample.bench, sample.pdf_link)]
    pdf_dir = ROOT / "data" / "raw" / "aws_hc" / "pdf_sample"
    sample["path"] = [str(pdf_dir / Path(k).name) for k in sample["key"]]
    print(f"sampled {len(sample):,}; downloading...", flush=True)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda kv: download_pdf(*kv), [(k, Path(p)) for k, p in zip(sample["key"], sample["path"])]))
    sample = sample[[Path(p).exists() for p in sample["path"]]].reset_index(drop=True)
    print(f"{len(sample):,} PDFs on disk; reading...", flush=True)
    with ProcessPoolExecutor(6) as pool:
        feats = list(pool.map(read_features, zip(sample["path"], sample["decided"]), chunksize=20))
    out = pd.concat([sample[["cnr", "court", "bench", "year", "mapped", "bail_type", "decided"]], pd.DataFrame(feats)], axis=1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(args.out, index=False)
    print("failed to read:", int(out["failed"].sum()), flush=True)
    out["has_text"] = out["n_chars"] > 200
    out["has_sections"] = out["sections"] != ""
    out["has_ipc_ndps_pocso"] = out["sections"].str.contains("IPC:|NDPS:|POCSO:")
    out["has_bns"] = out["sections"].str.contains("BNS:")
    out["has_custody"] = out["custody_days"].notna()
    cols = ["has_text", "has_sections", "has_ipc_ndps_pocso", "has_bns", "has_custody"]
    summary = out.groupby("court")[cols].mean().round(2)
    summary.insert(0, "n", out.groupby("court").size())
    print(summary.to_string())
    print("ALL", len(out), out[cols].mean().round(3).to_dict())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
