"""Fresh-sample check of the candidate rule 'Jharkhand disposal wording "Bail" means granted' (spec amendment 2026-11-02).

  python scripts/jharkhand_bail_v2.py draw    draw 150 orders (seed 20261102), fetch PDFs, write the blind sheet and key
  python scripts/jharkhand_bail_v2.py opus    second-reader sheet: every item not labelled granted + 20 random granted (seed 20261103)
  python scripts/jharkhand_bail_v2.py score   apply the four fixed bars to the final labels

Everything is written under artifacts/awsdata/jharkhand_bail/ (gitignored); sheets contain order text, never share or
upload them. Reader labels go to labels.csv and opus_labels.csv (columns item_id, model_label) in the same folder.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bail_auditor.awsdata.outcome import map_outcome  # noqa: E402
from bail_auditor.awsdata.pdfs import pdf_edges  # noqa: E402
from bail_auditor.awsdata.rulecheck import SECOND_N, score_rule_check  # noqa: E402
from bail_auditor.awsdata.slim import pdf_key  # noqa: E402
from selection_v2 import MIN_CHARS, PDF, SEED as SELECTION_SEED, _fetch, _read  # noqa: E402

COURT, WORDING = "High Court of Jharkhand", "Bail"
OUT = ROOT / "artifacts" / "awsdata" / "jharkhand_bail"
SEED, OPUS_SEED, N = 20261102, 20261103, 150
EARLIER_CANDIDATES = 180          # the selection draw looked at int(120 * 1.5) candidates; all are excluded


def _tier() -> pd.DataFrame:
    tier = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet")
    tier = tier[(tier["court"] == COURT) & tier["bail_type"].isin(["regular", "anticipatory"])].copy()
    tier["wording"] = tier["disposal_nature"].fillna("").astype(str).str.strip()
    return tier


def draw() -> int:
    tier = _tier()
    earlier = tier[tier["disposal_nature"].map(map_outcome) == "other"].sample(frac=1, random_state=SELECTION_SEED).head(EARLIER_CANDIDATES)
    pool = tier[(tier["wording"] == WORDING) & ~tier["cnr"].isin(earlier["cnr"])]
    OUT.mkdir(parents=True, exist_ok=True)
    order = pool.sample(frac=1, random_state=SEED).head(int(N * 1.5)).copy()
    order["key"] = [pdf_key(y, c, b, p) for y, c, b, p in zip(order.part_year, order.court_code, order.bench, order.pdf_link)]
    order["path"] = [str(PDF / Path(k).name) for k in order["key"]]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(_fetch, zip(order["key"], order["path"])))
    have = order[[Path(p).exists() for p in order["path"]]]
    with ProcessPoolExecutor(6) as ex:
        texts = list(ex.map(_read, have["path"], chunksize=10))
    have = have.assign(text=texts)
    have = have[have["text"].str.len() >= MIN_CHARS]
    first_n, kept = order.head(N), have.head(N)
    replaced = int((~first_n["cnr"].isin(kept["cnr"])).sum())
    ids = [f"jhbail-{i + 1:03d}" for i in range(len(kept))]
    pd.DataFrame({"item_id": ids, "order_end_wide": kept["text"].to_numpy()}).to_csv(OUT / "sheet.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame({"item_id": ids, "year": kept["part_year"].to_numpy(), "bail_type": kept["bail_type"].to_numpy()}).to_csv(
        OUT / "key.csv", index=False, encoding="utf-8-sig")
    print(f"{len(kept)} items (target {N}), replaced {replaced}, pool {len(pool):,}; years {kept['part_year'].value_counts().sort_index().to_dict()}")
    return 0


def opus() -> int:
    sheet = pd.read_csv(OUT / "sheet.csv", keep_default_na=False, encoding="utf-8-sig")
    first = pd.read_csv(OUT / "labels.csv", keep_default_na=False)
    merged = sheet.merge(first, on="item_id", validate="one_to_one")
    not_granted = merged[merged["model_label"] != "granted"]
    granted = merged[merged["model_label"] == "granted"]
    if len(granted) < SECOND_N:
        raise SystemExit(f"only {len(granted)} granted items; the amendment needs {SECOND_N} to draw from")
    pick = pd.concat([not_granted, granted.sample(SECOND_N, random_state=OPUS_SEED)])
    pick[["item_id", "order_end_wide"]].to_csv(OUT / "opus_sheet.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame({"item_id": pick["item_id"], "kind": ["not_granted"] * len(not_granted) + ["random_granted"] * SECOND_N}).to_csv(
        OUT / "opus_key.csv", index=False)
    print(f"second reader: {len(not_granted)} not-granted items + {SECOND_N} random granted = {len(pick)}")
    return 0


def score() -> int:
    first = pd.read_csv(OUT / "labels.csv", keep_default_na=False).set_index("item_id")["model_label"]
    second = pd.read_csv(OUT / "opus_labels.csv", keep_default_na=False).set_index("item_id")["model_label"]
    key = pd.read_csv(OUT / "opus_key.csv", keep_default_na=False).set_index("item_id")["kind"]
    missing = sorted(set(key.index) - set(second.index))
    if missing:
        raise SystemExit(f"second reader has not labelled {len(missing)} items")
    final = first.copy()
    final.loc[second.index] = second               # the second reader's label is final where it re-read the item
    randoms = key[key == "random_granted"].index
    agree = int((second.loc[randoms] == first.loc[randoms]).sum())
    result = score_rule_check(final.tolist(), agree, len(randoms))
    result["first_reader"] = first.value_counts().to_dict()
    (OUT / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    raise SystemExit({"draw": draw, "opus": opus, "score": score}.get(cmd, lambda: print(__doc__) or 2)())
