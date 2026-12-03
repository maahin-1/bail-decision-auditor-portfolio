"""Read HEAD and TAIL text windows for the 66k sampled orders, locally, for the classifier ladder.

Writes artifacts/awsdata/model_text_v2.parquet (gitignored; contains order text, never share or upload).
Prints counts only.
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.categories import crime_category  # noqa: E402
from bail_auditor.awsdata.modeltext import windows  # noqa: E402
from bail_auditor.awsdata.pdfs import pdf_edges  # noqa: E402

PDF_DIR = ROOT / "data" / "raw" / "aws_hc" / "pdf_sample"


def read(path):
    return windows(pdf_edges(Path(path)))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "awsdata" / "model_text_v2.parquet")
    args = parser.parse_args(argv)
    feats = pd.read_parquet(ROOT / "artifacts" / "awsdata" / "features_v2.parquet")
    links = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet", columns=["cnr", "decided", "pdf_link"])
    merged = feats.merge(links, on=["cnr", "decided"], how="left").drop_duplicates(["cnr", "decided"]).reset_index(drop=True)
    merged["path"] = [str(PDF_DIR / str(p).rsplit("/", 1)[-1]) for p in merged["pdf_link"]]
    print(f"{len(merged):,} orders; reading...", flush=True)
    with ProcessPoolExecutor(6) as pool:
        texts = list(pool.map(read, merged["path"], chunksize=50))
    out = pd.DataFrame({
        "court": merged["court"], "bail_type": merged["bail_type"], "year": merged["year"],
        "crime_category": merged["sections"].map(lambda s: crime_category(s) or "none"),
        "label": (merged["mapped"] == "granted").astype(int),
        "head": [h for h, _ in texts], "tail": [t for _, t in texts],
    })
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(args.out, index=False)
    print("DONE", len(out), "empty head:", int((out["head"] == "").sum()), "label mean", round(out["label"].mean(), 3), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
