"""Reread the offence sections of every features table the current dashboard uses (spec 2026-11-11, parser2 current).

  python scripts/resections_all_v2.py

Rereads the first three pages of each cached PDF with the fixed section reader (the same reader and page window as
resections_v2.py) and replaces only the `sections` field. Writes new files and never overwrites an existing one:
  features_v2_parser2.parquet, features_v2_validated8_parser2_rule{A,B}.parquet, features_v2_validated5_parser2_rule{A,B}.parquet
and resections_all_v2.json (counts only). The four-court parser2 tables from 2026-11-06 are not touched.
No order text is stored.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bail_auditor.awsdata.resection import KEYS, apply_new_sections  # noqa: E402
from bail_auditor.awsdata.slim import pdf_key  # noqa: E402
from resections_v2 import PDF_DIR, read_sections  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"
TABLES = {  # source -> output
    "features_v2.parquet": "features_v2_parser2.parquet",
    "features_v2_validated8_ruleA.parquet": "features_v2_validated8_parser2_ruleA.parquet",
    "features_v2_validated8_ruleB.parquet": "features_v2_validated8_parser2_ruleB.parquet",
    "features_v2_validated5_ruleA.parquet": "features_v2_validated5_parser2_ruleA.parquet",
    "features_v2_validated5_ruleB.parquet": "features_v2_validated5_parser2_ruleB.parquet",
}


def main() -> int:
    existing = [out for out in TABLES.values() if (AW / out).exists()]
    if existing:
        print(f"REFUSED: outputs already exist, not overwritten: {existing}", file=sys.stderr)
        return 2
    tier = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet",
                           columns=["cnr", "decided", "bench", "pdf_link", "court_code", "part_year"])
    tier["path"] = [str(PDF_DIR / Path(pdf_key(y, c, b, p)).name)
                    for y, c, b, p in zip(tier.part_year, tier.court_code, tier.bench, tier.pdf_link)]
    tier = tier.drop_duplicates(KEYS)[KEYS + ["path"]]
    tables = {src: pd.read_parquet(AW / src) for src in TABLES}
    keys = pd.concat([t[KEYS] for t in tables.values()]).drop_duplicates().merge(tier, on=KEYS, how="left")
    keys["on_disk"] = [isinstance(p, str) and Path(p).exists() for p in keys["path"]]
    todo = keys[keys["on_disk"]].reset_index(drop=True)
    print(f"{len(keys):,} distinct orders; {len(todo):,} PDFs on disk; reading...", flush=True)
    with ProcessPoolExecutor(6) as pool:
        todo["new_sections"] = list(pool.map(read_sections, todo["path"], chunksize=40))
    new = keys[KEYS].merge(todo[KEYS + ["new_sections"]], on=KEYS, how="left")
    summary = {"orders_distinct": int(len(keys)), "pdfs_on_disk": int(len(todo)), "tables": {}}
    for src, out_name in TABLES.items():
        out, per_court = apply_new_sections(tables[src], new)
        out.to_parquet(AW / out_name, index=False)
        summary["tables"][out_name] = per_court
        print(out_name, len(out), flush=True)
    (AW / "resections_all_v2.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
