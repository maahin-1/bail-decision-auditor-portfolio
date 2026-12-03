"""Reread the offence sections of the four-court orders with the fixed section reader (spec amendment 2026-11-06, step A).

Takes features_v2_validated4_rule{A,B}.parquet, rereads the first three pages of each cached PDF and replaces only the
`sections` field. Outcome, bail type, year, custody and the rule-recovered flag are unchanged. Orders whose PDF is not on
disk, or cannot be read, keep their old sections and are counted. Writes features_v2_validated4_parser2_rule{A,B}.parquet
and resections_v2.json (counts only). No order text is stored.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.categories import crime_category  # noqa: E402
from bail_auditor.awsdata.features import offence_sections  # noqa: E402
from bail_auditor.awsdata.pdfs import pdf_pages  # noqa: E402
from bail_auditor.awsdata.readfeatures import HEAD_PAGES  # noqa: E402
from bail_auditor.awsdata.slim import pdf_key  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"
PDF_DIR = ROOT / "data" / "raw" / "aws_hc" / "pdf_sample"


def read_sections(path):
    """New section cell for one order, or None if the PDF is missing or unreadable."""
    try:
        pages = pdf_pages(Path(path))
    except Exception:
        return None
    if not pages:
        return None
    pairs = offence_sections("\n".join(pages[:HEAD_PAGES]))
    return ";".join(f"{act}:{num}" for act, num in pairs)


def main() -> int:
    tier = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet",
                           columns=["cnr", "decided", "bench", "pdf_link", "court_code", "part_year"])
    tier["path"] = [str(PDF_DIR / Path(pdf_key(y, c, b, p)).name)
                    for y, c, b, p in zip(tier.part_year, tier.court_code, tier.bench, tier.pdf_link)]
    tier = tier.drop_duplicates(["cnr", "decided", "bench"])[["cnr", "decided", "bench", "path"]]
    tables = {rule: pd.read_parquet(AW / f"features_v2_validated4_rule{rule}.parquet") for rule in ("A", "B")}
    keys = pd.concat([t[["cnr", "decided", "bench"]] for t in tables.values()]).drop_duplicates()
    keys = keys.merge(tier, on=["cnr", "decided", "bench"], how="left")
    keys["on_disk"] = [isinstance(p, str) and Path(p).exists() for p in keys["path"]]
    todo = keys[keys["on_disk"]].reset_index(drop=True)
    print(f"{len(keys):,} distinct orders; {len(todo):,} PDFs on disk; reading...", flush=True)
    with ProcessPoolExecutor(6) as pool:
        todo["new_sections"] = list(pool.map(read_sections, todo["path"], chunksize=20))
    new = keys.merge(todo[["cnr", "decided", "bench", "new_sections"]], on=["cnr", "decided", "bench"], how="left")
    summary = {}
    for rule, table in tables.items():
        merged = table.merge(new[["cnr", "decided", "bench", "new_sections"]], on=["cnr", "decided", "bench"], how="left")
        merged = merged.drop_duplicates(subset=table.columns.tolist()).reset_index(drop=True) if len(merged) != len(table) else merged
        reread = merged["new_sections"].notna()
        old = merged["sections"].fillna("")
        sections = merged["new_sections"].where(reread, old)
        had = old.map(lambda s: crime_category(s) is not None)
        has = sections.map(lambda s: crime_category(s) is not None)
        changed = has & had & (old.map(crime_category) != sections.map(crime_category))
        out = merged.drop(columns=["new_sections"]).assign(sections_old=old, sections=sections)
        out.to_parquet(AW / f"features_v2_validated4_parser2_rule{rule}.parquet", index=False)
        per_court = {}
        for court, part in out.assign(had=had, has=has, changed=changed, reread=reread, granted=out["mapped"] == "granted").groupby("court"):
            gained = part["has"] & ~part["had"]
            per_court[court] = {
                "orders": int(len(part)), "reread": int(part["reread"].sum()), "not_reread": int((~part["reread"]).sum()),
                "category_before": float(part["had"].mean()), "category_after": float(part["has"].mean()),
                "gained": int(gained.sum()), "lost": int((part["had"] & ~part["has"]).sum()), "changed_category": int(part["changed"].sum()),
                "granted_share_gained": float(part.loc[gained, "granted"].mean()) if gained.any() else None,
                "granted_share_rest": float(part.loc[~gained, "granted"].mean()),
            }
        summary[f"rule{rule}"] = per_court
        print(rule, json.dumps({c: {k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items()} for c, d in per_court.items()}, indent=1), flush=True)
    (AW / "resections_v2.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
