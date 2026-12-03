"""Outcome-label check for Rajasthan (spec amendment 2026-11-03): same procedure as the 2026-10-28 five-court check.

  python scripts/rajasthan_check_v2.py draw         60 granted + 60 denied sampled orders (seed 7), 3,000-character endings
  python scripts/rajasthan_check_v2.py score        first reader's labels vs the mapped labels, frozen scorer and bars
  python scripts/rajasthan_check_v2.py sheets       second-reader sheet: every item that differs plus 20 random agreed (seed 20261027)
  python scripts/rajasthan_check_v2.py spotscore    second reader's labels: "model-validated (owner-delegated)" or "not validated"

Everything is written under artifacts/awsdata/rajasthan_check/ (gitignored). Sheets contain order text: never share or upload
them. Reader labels go to labels.csv and spot/opus_labels.csv (columns item_id, model_label). Kept apart from the eight-court
files so their scores are not touched. Never "hand-checked": no human has read these orders.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.handcheck import draw_sample, make_files, score_sheets  # noqa: E402
from bail_auditor.awsdata.pdfs import pdf_edges  # noqa: E402
from bail_auditor.awsdata.spotcheck import score_spot  # noqa: E402
from bail_auditor.awsdata.widesheet import find_row, wide_text  # noqa: E402

COURT, SLUG = "High Court Of Rajasthan", "high_court_of_rajasthan"
AW = ROOT / "artifacts" / "awsdata"
OUT = AW / "rajasthan_check"
SPOT = OUT / "spot"
PDF_DIR = ROOT / "data" / "raw" / "aws_hc" / "pdf_sample"
SEED, N_AGREED = 20261027, 20


def draw() -> int:
    if (OUT / "sheet_wide.csv").exists():
        print("REFUSED: the sheet already exists (delete it first to redraw)", file=sys.stderr)
        return 2
    feats = pd.read_parquet(AW / "features_v2.parquet")
    links = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet", columns=["cnr", "decided", "pdf_link"])
    merged = feats.merge(links, on=["cnr", "decided"], how="left").drop_duplicates(["cnr", "decided"]).reset_index(drop=True)
    text = pd.read_parquet(AW / "model_text_v2.parquet", columns=["court", "bail_type", "crime_category", "label", "tail"])
    assert len(text) == len(merged), "model_text_v2 rows no longer line up with the features"
    text = text.assign(pdf_link=merged["pdf_link"])
    table = text[(text["court"] == COURT) & (text["crime_category"] != "none") & (text["tail"] != "")]
    files = make_files(draw_sample(table, 60, seed=7), OUT / "handcheck")
    sheet = pd.read_csv(files[COURT]["sheet"], keep_default_na=False, encoding="utf-8-sig")
    wide, window = [], []
    for end in sheet["order_end"]:
        row = find_row(end, text, COURT)
        path = PDF_DIR / str(text.at[row, "pdf_link"]).rsplit("/", 1)[-1] if row is not None else None
        body = wide_text(pdf_edges(path, first=0, last=3)) if path is not None and path.exists() else ""
        wide.append(body or end)          # an item that cannot be matched keeps its 1,000-character ending; none is dropped
        window.append("pdf_3000" if body else "sheet_1000")
    pd.DataFrame({"item_id": sheet["item_id"], "order_end_wide": wide, "window": window}).to_csv(
        OUT / "sheet_wide.csv", index=False, encoding="utf-8-sig")
    print(f"{COURT}: {len(sheet)} items, kept the 1,000-character ending for {window.count('sheet_1000')}")
    return 0


def _joined() -> pd.DataFrame:
    wide = pd.read_csv(OUT / "sheet_wide.csv", keep_default_na=False, encoding="utf-8-sig")
    key = pd.read_csv(OUT / "handcheck" / f"key_{SLUG}.csv", keep_default_na=False, encoding="utf-8-sig")
    reader = pd.read_csv(OUT / "labels.csv", keep_default_na=False)
    return wide.merge(key, on="item_id", validate="one_to_one").merge(reader, on="item_id", validate="one_to_one")


def score() -> int:
    frame = _joined()
    copy = OUT / "scored.csv"
    pd.DataFrame({"item_id": frame["item_id"], "order_end": "", "human_label": frame["model_label"]}).to_csv(copy, index=False, encoding="utf-8-sig")
    result = score_sheets({COURT: {"sheet": copy, "key": OUT / "handcheck" / f"key_{SLUG}.csv"}})
    result["note"] = "MODEL-READ (full ending), not hand-checked. Status 'pass' here means 'model-read, spot-check pending'."
    (OUT / "score.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["courts"][COURT], indent=2))
    print("overall", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in result["overall"].items()})
    return 0


def sheets() -> int:
    if (SPOT / "opus_sheet.csv").exists():
        print("REFUSED: the second-reader sheet already exists", file=sys.stderr)
        return 2
    SPOT.mkdir(parents=True, exist_ok=True)
    frame = _joined()
    differ = frame[frame["model_label"] != frame["mapped"]]
    agreed = frame[frame["model_label"] == frame["mapped"]]
    picked = pd.concat([differ, agreed.sample(min(N_AGREED, len(agreed)), random_state=SEED)]).sample(frac=1, random_state=SEED)
    picked[["item_id", "order_end_wide"]].to_csv(SPOT / "opus_sheet.csv", index=False, encoding="utf-8-sig")
    picked.assign(kind=["differ" if i in set(differ["item_id"]) else "agreed" for i in picked["item_id"]])[
        ["item_id", "mapped", "model_label", "kind"]].to_csv(SPOT / "key.csv", index=False, encoding="utf-8-sig")
    print(f"{COURT}: {len(picked)} items for the second reader ({len(differ)} differ, {len(picked) - len(differ)} random agreed)")
    return 0


def spotscore() -> int:
    key = pd.read_csv(SPOT / "key.csv", keep_default_na=False, encoding="utf-8-sig")
    reader = pd.read_csv(SPOT / "opus_labels.csv", keep_default_na=False)
    sheet = pd.DataFrame({"item_id": key["item_id"], "human_label": key["item_id"].map(dict(zip(reader["item_id"], reader["model_label"]))).fillna("")})
    full = pd.read_csv(OUT / "handcheck" / f"key_{SLUG}.csv", keep_default_na=False, encoding="utf-8-sig")
    scored = score_spot(sheet, key, full["mapped"].value_counts().to_dict())
    scored["status"] = {"validated": "model-validated (owner-delegated)", "not_validated": "not validated"}.get(scored["status"], scored["status"])
    scored["note"] = "Second MODEL reader (Opus), owner-delegated. No human read these orders. Not hand-checked."
    (OUT / "spotscore_model.json").write_text(json.dumps(scored, indent=2), encoding="utf-8")
    print(json.dumps(scored, indent=2))
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    raise SystemExit({"draw": draw, "score": score, "sheets": sheets, "spotscore": spotscore}.get(cmd, lambda: print(__doc__) or 2)())
