import hashlib
import json
import re
from pathlib import Path

import pandas as pd

# Never kept past ingest: names of judges and parties, order text and markup (FR-6).
FORBIDDEN = ("judge", "title", "description", "raw_html")

SLIM_COLUMNS = ["cnr", "court", "bench", "registered", "decided", "year", "disposal_nature", "prefix", "pdf_link"]


def slim_frame(df: pd.DataFrame, bench: str) -> pd.DataFrame:
    """Reduce one raw metadata table to structure only. The case-type prefix (text before the first '/')
    is derived from the title and the title itself is then dropped."""
    out = pd.DataFrame({
        "cnr": df["cnr"].astype("string"),
        "court": df["court"].astype("string").str.strip(),
        "bench": bench,
        "registered": pd.to_datetime(df["date_of_registration"], format="%d-%m-%Y", errors="coerce"),
        "decided": pd.to_datetime(df["decision_date"], errors="coerce"),
        "disposal_nature": df["disposal_nature"].astype("string").str.strip(),
        "prefix": df["title"].astype("string").str.split("/", n=1).str[0].str.strip(),
        "pdf_link": df["pdf_link"].astype("string"),
    })
    out["year"] = out["decided"].dt.year.astype("Int64")
    out = out.drop_duplicates(["cnr", "decided"]).reset_index(drop=True)
    return out[SLIM_COLUMNS]


_NEEDED = ["court", "title", "cnr", "date_of_registration", "decision_date", "disposal_nature", "pdf_link"]
_NAME = re.compile(r"year=(\d{4})__court=(\d+_\d+)__bench=(.+?)__metadata\.parquet$")


def build_slim(raw_dir: Path, out_dir: Path) -> dict:
    """Slim every downloaded metadata file into one table per partition year and write a hash manifest.
    Only the columns needed are read, so the heavy raw_html column never enters memory."""
    out_dir.mkdir(parents=True, exist_ok=True)
    by_year: dict[str, list[pd.DataFrame]] = {}
    for path in sorted(Path(raw_dir).glob("*.parquet")):
        match = _NAME.search(path.name)
        if not match:
            continue
        year, court_code, bench = match.groups()
        frame = slim_frame(pd.read_parquet(path, columns=_NEEDED), bench)
        frame["court_code"], frame["part_year"] = court_code, int(year)
        by_year.setdefault(year, []).append(frame)
    manifest = {"years": {}}
    for year, frames in sorted(by_year.items()):
        table = pd.concat(frames, ignore_index=True).drop_duplicates(["cnr", "decided"]).reset_index(drop=True)
        target = out_dir / f"slim_{year}.parquet"
        table.to_parquet(target, index=False)
        manifest["years"][year] = {"rows": len(table), "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def pdf_key(part_year, court_code, bench, pdf_link) -> str:
    """S3 key of an order PDF, from the partition fields kept in the slim table."""
    return f"data/pdf/year={part_year}/court={court_code}/bench={bench}/{str(pdf_link).rsplit('/', 1)[-1]}"
