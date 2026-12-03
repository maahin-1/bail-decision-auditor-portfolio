"""Automated cross-check of mapped outcomes against order text on a stratified sample of Tier A bail orders.

Downloads the sampled PDFs (about 100 KB each) to data/raw/aws_hc/pdf_sample, reads the end of each order, and
prints per-court agreement and coverage as counts. Order text is not written anywhere except the PDFs.
Reported as an automated check only; it does not satisfy the hand-check bar.
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.crosscheck import agreement, operative_label  # noqa: E402
from bail_auditor.awsdata.pdfs import download_pdf, pdf_pages  # noqa: E402
from bail_auditor.awsdata.outcome import map_outcome  # noqa: E402
from bail_auditor.awsdata.slim import pdf_key  # noqa: E402

COURTS = ["Allahabad High Court", "High Court Of Rajasthan", "High Court of Kerala", "High Court of Uttarakhand",
          "High Court of Jharkhand", "Bombay High Court", "Orissa High Court", "Gauhati High Court",
          "High Court of Himachal Pradesh"]


def pdf_text(path: Path) -> str:
    return "\n".join(pdf_pages(path)[-3:])


def fetch(item):
    key, target = item
    return download_pdf(key, target)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-class", type=int, default=30)
    parser.add_argument("--seed", type=int, default=20261018)
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "awsdata" / "crosscheck.json")
    args = parser.parse_args(argv)
    table = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet")
    table["mapped"] = table["disposal_nature"].map(map_outcome)
    table = table[table["mapped"].isin(["granted", "denied"]) & table["court"].isin(COURTS)]
    sample = pd.concat([g.sample(min(len(g), args.per_class), random_state=args.seed) for _, g in table.groupby(["court", "mapped"])])
    sample["key"] = [pdf_key(y, c, b, p) for y, c, b, p in zip(sample.part_year, sample.court_code, sample.bench, sample.pdf_link)]
    pdf_dir = ROOT / "data" / "raw" / "aws_hc" / "pdf_sample"
    sample["path"] = [pdf_dir / Path(k).name for k in sample["key"]]
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(fetch, zip(sample["key"], sample["path"])))
    rows, missing = [], 0
    for r in sample.itertuples():
        if not r.path.exists():
            missing += 1
            continue
        rows.append((r.court, r.mapped, operative_label(pdf_text(r.path))))
    result = agreement(rows)
    result["_downloads_missing"] = missing
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    for court, b in result.items():
        if court.startswith("_"):
            print(court, b)
        else:
            rate = "n/a" if b["agreement"] is None else f"{b['agreement']:.2f}"
            print(f"{court:35s} sampled {b['sampled']:3d} called {b['called']:3d} agree {b['agree']:3d} agreement {rate} coverage {b['coverage']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
