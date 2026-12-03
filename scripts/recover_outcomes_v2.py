"""Recover outcomes for "Disposed Off"-style Tier A bail orders (spec amendment 2026-10-25).

  python scripts/recover_outcomes_v2.py run     sample, download, read the order ends, label with the frozen rule
  python scripts/recover_outcomes_v2.py sheets  blind hand-check sheets for the recovered labels
  python scripts/recover_outcomes_v2.py score   score the filled sheets with the frozen bars

Outputs go under artifacts/awsdata/ (gitignored; the tail text can carry names, never share or upload it).
Prints counts only. Recovered labels are unvalidated until the hand check passes.
"""
import argparse
import json
import logging
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.handcheck import draw_sample, make_files, score_sheets  # noqa: E402
from bail_auditor.awsdata.outcome import map_outcome  # noqa: E402
from bail_auditor.awsdata.pdfs import download_pdf, pdf_edges  # noqa: E402
from bail_auditor.awsdata.recover import coverage, in_pool, recover_label  # noqa: E402
from bail_auditor.awsdata.slim import pdf_key  # noqa: E402

COURTS = ["Orissa High Court", "Gauhati High Court", "Bombay High Court", "High Court of Himachal Pradesh",
          "High Court of Jharkhand", "High Court of Delhi", "Allahabad High Court", "High Court of Kerala"]
SHEET_COURTS = ["Orissa High Court", "Gauhati High Court", "Bombay High Court"]
TIER_A = ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet"
PDF_DIR = ROOT / "data" / "raw" / "aws_hc" / "pdf_sample"
OUT = ROOT / "artifacts" / "awsdata" / "recovered_v2.parquet"
SHEETS = ROOT / "artifacts" / "awsdata" / "handcheck_recovered"


def fetch(item):
    key, path = item
    return download_pdf(key, Path(path))


def read(path):
    return pdf_edges(Path(path), first=0, last=3)


def run(per_court: int, seed: int) -> int:
    table = pd.read_parquet(TIER_A)
    table = table[table["court"].isin(COURTS) & table["bail_type"].isin(["regular", "anticipatory"])]
    table = table[table["disposal_nature"].map(map_outcome).eq("other") & table["disposal_nature"].map(in_pool)]
    print("pool per court:", table.groupby("court").size().to_dict(), flush=True)
    sample = pd.concat([g.sample(min(len(g), per_court), random_state=seed) for _, g in table.groupby("court")], ignore_index=True)
    sample["key"] = [pdf_key(y, c, b, p) for y, c, b, p in zip(sample.part_year, sample.court_code, sample.bench, sample.pdf_link)]
    sample["path"] = [str(PDF_DIR / Path(k).name) for k in sample["key"]]
    print(f"{len(sample):,} sampled; downloading...", flush=True)
    with ThreadPoolExecutor(4) as pool:
        for i, _ in enumerate(pool.map(fetch, zip(sample["key"], sample["path"])), 1):
            if i % 1000 == 0:
                print("downloaded", i, flush=True)
    sample = sample[[Path(p).exists() for p in sample["path"]]].reset_index(drop=True)
    print(f"{len(sample):,} on disk; reading...", flush=True)
    with ProcessPoolExecutor(6) as pool:
        tails = list(pool.map(read, sample["path"], chunksize=50))
    sample["tail"] = [t[-2500:] for t in tails]
    sample["wording"] = sample["disposal_nature"].fillna("<blank>").replace("", "<blank>")
    sample["label"] = [recover_label(t) for t in sample["tail"]]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sample[["cnr", "decided", "court", "bail_type", "wording", "label", "tail"]].to_parquet(OUT, index=False)
    for (court, wording), b in sorted(coverage(sample).items(), key=lambda kv: -kv[1]["n"]):
        if b["n"] >= 25:
            print(f"{court:34s} {wording[:32]:32s} n {b['n']:5d} called {b['called']:5d} ({b['called'] / b['n']:.0%}) granted {b['granted']:5d} denied {b['denied']:5d}")
    print("empty tail:", int((sample["tail"].str.strip() == "").sum()), flush=True)
    return 0


def sheets() -> int:
    table = pd.read_parquet(OUT)
    table = table[table["court"].isin(SHEET_COURTS) & table["label"].isin(["granted", "denied"]) & (table["tail"].str.strip() != "")]
    table = table.assign(label=(table["label"] == "granted").astype(int))
    files = make_files(draw_sample(table, 60, seed=7), SHEETS)
    for court, f in files.items():
        print(f"{court}: {len(pd.read_csv(f['sheet']))} items -> {f['sheet']}")
    return 0


def score() -> int:
    slug = lambda c: "".join(ch if ch.isalnum() else "_" for ch in c.lower()).strip("_")
    files = {c: {"sheet": SHEETS / f"sheet_{slug(c)}.csv", "key": SHEETS / f"key_{slug(c)}.csv"} for c in SHEET_COURTS}
    result = score_sheets(files)
    (SHEETS / "score.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["run", "sheets", "score"])
    parser.add_argument("--per-court", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20261025)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    if args.command == "run":
        return run(args.per_court, args.seed)
    return sheets() if args.command == "sheets" else score()


if __name__ == "__main__":
    raise SystemExit(main())
