"""Wider blind sheets for the three court-typed hand-check courts (spec amendment 2026-10-27).

Maps each sheet item back to its order (unique tail match, same court), reads the last three pages of the PDF
already on disk, and writes the last 3,000 characters to artifacts/awsdata/model_check_wide/sheet_<court>.csv
(columns item_id, order_end_wide). No labels and no keys are written there. The files contain order text: never
share or upload them. Prints counts only.
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.pdfs import pdf_edges  # noqa: E402
from bail_auditor.awsdata.widesheet import find_row, wide_text  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"
PDF_DIR = ROOT / "data" / "raw" / "aws_hc" / "pdf_sample"
OUT = AW / "model_check_wide"
COURTS = {"allahabad_high_court": "Allahabad High Court", "high_court_of_kerala": "High Court of Kerala",
          "high_court_of_uttarakhand": "High Court of Uttarakhand", "bombay_high_court": "Bombay High Court",
          "gauhati_high_court": "Gauhati High Court", "high_court_of_himachal_pradesh": "High Court of Himachal Pradesh",
          "high_court_of_jharkhand": "High Court of Jharkhand", "orissa_high_court": "Orissa High Court"}


def main() -> int:
    feats = pd.read_parquet(AW / "features_v2.parquet")
    links = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet", columns=["cnr", "decided", "pdf_link"])
    merged = feats.merge(links, on=["cnr", "decided"], how="left").drop_duplicates(["cnr", "decided"]).reset_index(drop=True)
    text = pd.read_parquet(AW / "model_text_v2.parquet", columns=["court", "tail"])
    assert len(text) == len(merged), "model_text_v2 rows no longer line up with the features"
    text = text.assign(pdf_link=merged["pdf_link"])
    OUT.mkdir(parents=True, exist_ok=True)
    for slug, court in COURTS.items():
        if (OUT / f"sheet_{slug}.csv").exists() or not (AW / "handcheck" / f"sheet_{slug}.csv").exists():
            continue                      # already built, or no blind sheet drawn for this court
        sheet = pd.read_csv(AW / "handcheck" / f"sheet_{slug}.csv", keep_default_na=False, encoding="utf-8-sig")
        wide, window, unmatched, short = [], [], 0, 0
        for end in sheet["order_end"]:
            row = find_row(end, text, court)
            path = PDF_DIR / str(text.at[row, "pdf_link"]).rsplit("/", 1)[-1] if row is not None else None
            body = wide_text(pdf_edges(path, first=0, last=3)) if path is not None and path.exists() else ""
            unmatched += not body
            short += 0 < len(body) < 1500
            # An item that cannot be matched keeps the 1,000-character ending it already had; it is never dropped.
            wide.append(body or end)
            window.append("pdf_3000" if body else "sheet_1000")
        pd.DataFrame({"item_id": sheet["item_id"], "order_end_wide": wide, "window": window}).to_csv(
            OUT / f"sheet_{slug}.csv", index=False, encoding="utf-8-sig")
        print(f"{court}: {len(sheet)} items, kept 1,000-char ending for {unmatched}, short orders (<1,500 chars) {short}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
