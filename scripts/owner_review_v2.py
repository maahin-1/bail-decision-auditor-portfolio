"""Review sheets for the project owner (the two human checks the project still needs).

  python scripts/owner_review_v2.py make     write both sheets under artifacts/owner_review/ (never overwrites a filled one)
  python scripts/owner_review_v2.py score    count agreement and verdicts from the filled sheets

1. handcheck_sheet.csv (30 orders, shuffled, group hidden): fill human_label with granted, denied or unclear from the end of the
   order. 10 are Jharkhand orders with the wording "Bail" from 2020-2021 and 10 from 2022-2025 (the rule rests on the wording
   meaning the same in every year); 10 are orders with a recorded outcome drawn from the eight-court spot sheets.
2. mismatch_review.csv (48 cases): the crime-type label and the cited law sections disagree; fill owner_verdict with label_ok,
   label_wrong or arguable (TRD section 5 review).

Sheets contain order text or case summaries: never share or upload them. Your labels take precedence over any model reader's.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.ownercheck import agreement_by_group, delegated_reading, verdict_counts  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"
OUT = ROOT / "artifacts" / "owner_review"
SEED = 20261103


def make() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT / "handcheck_sheet.csv").exists() or (OUT / "mismatch_review.csv").exists():
        print("REFUSED: a review sheet already exists (it may hold your answers); move it away to redraw", file=sys.stderr)
        return 2
    jh = AW / "jharkhand_bail"
    sheet = pd.read_csv(jh / "sheet.csv", keep_default_na=False, encoding="utf-8-sig")
    key = pd.read_csv(jh / "key.csv", keep_default_na=False, encoding="utf-8-sig")
    first = pd.read_csv(jh / "labels.csv", keep_default_na=False)
    jhf = sheet.merge(key, on="item_id").merge(first, on="item_id")
    early = jhf[jhf["year"] <= 2021].sample(10, random_state=SEED).assign(group="jharkhand_bail_2020_2021")
    late = jhf[jhf["year"] >= 2022].sample(10, random_state=SEED).assign(group="jharkhand_bail_2022_2025")
    spot = []
    for sheet_path in sorted((AW / "model_check_wide" / "spotcheck").glob("sheet_*.csv")):
        slug = sheet_path.name[len("sheet_"):-len(".csv")]
        s = pd.read_csv(sheet_path, keep_default_na=False, encoding="utf-8-sig")
        k = pd.read_csv(AW / "model_check_wide" / "spotcheck" / f"key_{slug}.csv", keep_default_na=False, encoding="utf-8-sig")
        spot.append(s.merge(k, on="item_id")[lambda d: d["kind"] == "agreed"].assign(slug=slug))
    pool = pd.concat(spot, ignore_index=True)
    recorded = pool.sample(10, random_state=SEED).assign(group="recorded_outcome")
    items = pd.concat([early, late, recorded.assign(model_label=recorded["model_label"])], ignore_index=True)[
        ["order_end_wide", "group", "model_label"]].sample(frac=1, random_state=SEED).reset_index(drop=True)
    items["item_id"] = [f"owner-{i + 1:03d}" for i in range(len(items))]
    items[["item_id", "order_end_wide"]].assign(human_label="").to_csv(OUT / "handcheck_sheet.csv", index=False, encoding="utf-8-sig")
    items[["item_id", "group", "model_label"]].to_csv(OUT / "handcheck_key.csv", index=False, encoding="utf-8-sig")
    mism = pd.read_csv(ROOT / "artifacts" / "phase3" / "annotation_mismatches.csv", dtype=str, keep_default_na=False)
    unified = pd.read_csv(ROOT / "data" / "processed" / "unified_cases.csv", dtype=str, keep_default_na=False)[["case_id", "fact_summary"]]
    review = mism.merge(unified, on="case_id", validate="one_to_one").rename(columns={"crime_type": "crime_type_label"})
    review[["case_id", "crime_type_label", "region", "court", "ipc_sections_checked", "special_laws", "fact_summary"]].assign(
        owner_verdict="", owner_note="").to_csv(OUT / "mismatch_review.csv", index=False, encoding="utf-8-sig")
    print(f"handcheck_sheet.csv: {len(items)} orders; mismatch_review.csv: {len(review)} cases -> {OUT}")
    return 0


def score() -> int:
    result = {}
    hand = OUT / "handcheck_sheet.csv"
    if hand.exists():
        result["handcheck"] = agreement_by_group(pd.read_csv(hand, keep_default_na=False, encoding="utf-8-sig"),
                                                 pd.read_csv(OUT / "handcheck_key.csv", keep_default_na=False, encoding="utf-8-sig"))
    mism = OUT / "mismatch_review.csv"
    if mism.exists():
        result["mismatch_review"] = verdict_counts(pd.read_csv(mism, keep_default_na=False, encoding="utf-8-sig"))
    (OUT / "score.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


def score_delegated() -> int:
    """Independent agents' answers (amendment 2026-11-03). Status: agent-reviewed (owner-delegated); never hand-checked."""
    done = OUT / "delegated"
    labels = pd.read_csv(done / "handcheck_labels.csv", keep_default_na=False).rename(columns={"model_label": "human_label"})
    key = pd.read_csv(OUT / "handcheck_key.csv", keep_default_na=False, encoding="utf-8-sig")
    verdicts = pd.read_csv(done / "mismatch_verdicts.csv", keep_default_na=False)
    cases = pd.read_csv(OUT / "mismatch_review.csv", keep_default_na=False, encoding="utf-8-sig", dtype=str)
    if set(labels["item_id"]) != set(key["item_id"]) or set(verdicts["case_id"]) != set(cases["case_id"]):
        print("REFUSED: an answer file does not cover exactly the items on its sheet", file=sys.stderr)
        return 2
    groups = agreement_by_group(labels, key)
    result = {"status": "agent-reviewed (owner-delegated); not hand-checked; no person has read these orders",
              "handcheck": groups, "handcheck_reading": delegated_reading(groups), "mismatch_review": verdict_counts(verdicts)}
    (done / "score.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    raise SystemExit({"make": make, "score": score, "score-delegated": score_delegated}.get(cmd, lambda: print(__doc__) or 2)())
