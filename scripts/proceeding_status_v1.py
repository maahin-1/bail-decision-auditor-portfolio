"""Extraction status and cancellation status for every order the current tables use (spec 2026-11-12, sections A, C, F).

  python scripts/proceeding_status_v1.py

Rereads the first three pages of each cached PDF once and records, per order: extraction status, the recomputed offence
sections (to check them against the parser2 tables), and the three-state cancellation status with its basis. Progress,
elapsed time, failure counts and resumable chunk checkpoints go to the console; rerun the same command to resume. Never
overwrites its outputs. No order text is stored.
"""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.extraction import KEYS, parser_source_hash, read_order  # noqa: E402
from bail_auditor.awsdata.proceeding import RULE_ID  # noqa: E402
from bail_auditor.awsdata.reread import run_chunked  # noqa: E402
from bail_auditor.awsdata.slim import pdf_key  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"
PDF_DIR = ROOT / "data" / "raw" / "aws_hc" / "pdf_sample"
SOURCES = ["features_v2_parser2.parquet", "features_v2_validated8_parser2_ruleA.parquet", "features_v2_validated8_parser2_ruleB.parquet",
           "features_v2_validated5_parser2_ruleA.parquet", "features_v2_validated5_parser2_ruleB.parquet"]
OUT = AW / "proceeding_status_v1.parquet"
SUMMARY = AW / "proceeding_status_v1.json"
CHUNKS = AW / "proceeding_status_v1_chunks"


def main() -> int:
    if OUT.exists() or SUMMARY.exists():
        print(f"REFUSED: outputs already exist, not overwritten: {OUT.name}", file=sys.stderr)
        return 2
    tier = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet",
                           columns=KEYS + ["pdf_link", "court_code", "part_year"])
    tier["path"] = [str(PDF_DIR / Path(pdf_key(y, c, b, p)).name)
                    for y, c, b, p in zip(tier.part_year, tier.court_code, tier.bench, tier.pdf_link)]
    tier = tier.drop_duplicates(KEYS)[KEYS + ["path"]]
    keys = pd.concat([pd.read_parquet(AW / s, columns=KEYS) for s in SOURCES]).drop_duplicates().merge(tier, on=KEYS, how="left")
    keys["path"] = keys["path"].fillna("")
    keys = keys.sort_values(KEYS, kind="stable").reset_index(drop=True)
    print(f"{len(keys):,} distinct orders; {int(keys['path'].map(lambda p: bool(p) and Path(p).exists()).sum()):,} PDFs on disk", flush=True)
    results, failures = run_chunked(keys["path"].tolist(), read_order, CHUNKS, chunk=2000, workers=6, report=lambda line: print(line, flush=True))
    frame = pd.DataFrame(results)
    if len(frame) != len(keys):
        raise RuntimeError("result count differs from item count")
    for column in ("extraction_status", "cancellation_status", "cancellation_basis"):
        if column not in frame or frame[column].isna().any():
            raise RuntimeError(f"a worker failure left {column} empty; failures={failures}")
    out = pd.concat([keys[KEYS], frame], axis=1)
    out.to_parquet(OUT, index=False)
    revision = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    summary = {"rule_id": RULE_ID, "section_parser": "parser2", "section_parser_source_sha256": parser_source_hash(),
               "code_revision": revision, "spec": "the extraction-status and target specification of the private research project (not published)",
               "orders": int(len(out)), "worker_failures": int(failures),
               "extraction": out["extraction_status"].value_counts().to_dict(),
               "cancellation": out["cancellation_status"].value_counts().to_dict(),
               "cancellation_basis": out["cancellation_basis"].value_counts().to_dict()}
    SUMMARY.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
