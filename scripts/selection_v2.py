"""Selection check (spec amendment 2026-10-28): what do the orders without a recorded outcome look like?

  python scripts/selection_v2.py draw        draw the random samples, fetch the PDFs, write blind sheets and keys
  python scripts/selection_v2.py opus        draw the second-reader subset (20 items per court, seed 20261029)
  python scripts/selection_v2.py score       reader labels -> corrected court-level grant rates (counts and rates only)

Everything is written under artifacts/awsdata/selection/ (gitignored); sheets contain order text, never share or upload
them. Reader labels go to labels_<court>.csv and opus_labels_<court>.csv in the same folder.
"""
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.outcome import map_outcome  # noqa: E402
from bail_auditor.awsdata.pdfs import download_pdf, pdf_edges  # noqa: E402
from bail_auditor.awsdata.selection import corrected_rate  # noqa: E402
from bail_auditor.awsdata.slim import pdf_key  # noqa: E402
from bail_auditor.awsdata.widesheet import wide_text  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"
OUT = AW / "selection"
PDF = ROOT / "data" / "raw" / "aws_hc" / "pdf_sample"
SIZES = {"Bombay High Court": 120, "Gauhati High Court": 120, "High Court of Himachal Pradesh": 120,
         "High Court of Jharkhand": 120, "Orissa High Court": 120, "Allahabad High Court": 60,
         "High Court of Kerala": 60, "High Court of Uttarakhand": 60}
SEED, OPUS_SEED, OPUS_N = 20261028, 20261029, 20
MIN_CHARS = 200


def slug(court: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", court.lower()).strip("_")


def _fetch(item):
    return download_pdf(item[0], Path(item[1]))


def _read(path):
    return wide_text(pdf_edges(Path(path), first=0, last=3))


def draw() -> int:
    tier = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet")
    tier = tier[tier["court"].isin(SIZES) & tier["bail_type"].isin(["regular", "anticipatory"])].copy()
    tier["mapped"] = tier["disposal_nature"].map(map_outcome)
    OUT.mkdir(parents=True, exist_ok=True)
    totals = {}
    for court, g in tier.groupby("court"):
        totals[court] = {"granted": int((g["mapped"] == "granted").sum()), "denied": int((g["mapped"] == "denied").sum()),
                         "unrecorded": int((g["mapped"] == "other").sum())}
    (OUT / "totals.json").write_text(json.dumps(totals, indent=2), encoding="utf-8")
    pool = tier[tier["mapped"] == "other"]
    for court, n in SIZES.items():
        order = pool[pool["court"] == court].sample(frac=1, random_state=SEED).head(int(n * 1.5)).copy()
        order["key"] = [pdf_key(y, c, b, p) for y, c, b, p in zip(order.part_year, order.court_code, order.bench, order.pdf_link)]
        order["path"] = [str(PDF / Path(k).name) for k in order["key"]]
        with ThreadPoolExecutor(4) as ex:
            list(ex.map(_fetch, zip(order["key"], order["path"])))
        have = order[[Path(p).exists() for p in order["path"]]]
        with ProcessPoolExecutor(6) as ex:
            texts = list(ex.map(_read, have["path"], chunksize=10))
        have = have.assign(text=texts)
        have = have[have["text"].str.len() >= MIN_CHARS]
        # candidates are in draw order; the first n readable ones are kept, so unreadable ones are replaced by the next draw
        first_n = order.head(n)
        kept = have.head(n)
        replaced = int((~first_n["cnr"].isin(kept["cnr"])).sum())
        s = slug(court)
        ids = [f"{s}-{i + 1:03d}" for i in range(len(kept))]
        pd.DataFrame({"item_id": ids, "order_end_wide": kept["text"].to_numpy()}).to_csv(OUT / f"sheet_{s}.csv", index=False, encoding="utf-8-sig")
        wording = kept["disposal_nature"].fillna("<blank>").astype(str).str.strip().replace("", "<blank>")
        pd.DataFrame({"item_id": ids, "court": court, "wording": wording.to_numpy(), "bail_type": kept["bail_type"].to_numpy()}).to_csv(
            OUT / f"key_{s}.csv", index=False, encoding="utf-8-sig")
        print(f"{court}: {len(kept)} items (target {n}), replaced {replaced}, unrecorded orders in court {totals[court]['unrecorded']:,}")
    return 0


def opus() -> int:
    for court in SIZES:
        s = slug(court)
        sheet = pd.read_csv(OUT / f"sheet_{s}.csv", keep_default_na=False, encoding="utf-8-sig")
        pick = sheet.sample(min(OPUS_N, len(sheet)), random_state=OPUS_SEED)
        pick.to_csv(OUT / f"opus_sheet_{s}.csv", index=False, encoding="utf-8-sig")
        print(f"{court}: {len(pick)} items for the second reader")
    return 0


def score() -> int:
    totals = json.loads((OUT / "totals.json").read_text(encoding="utf-8"))
    result, agree_n, agree_k = {}, 0, 0
    for court in SIZES:
        s = slug(court)
        labels_path = OUT / f"labels_{s}.csv"
        if not labels_path.exists():
            continue
        labels = pd.read_csv(labels_path, keep_default_na=False)
        key = pd.read_csv(OUT / f"key_{s}.csv", keep_default_na=False, encoding="utf-8-sig")
        merged = key.merge(labels, on="item_id", validate="one_to_one")
        sample = {k: int((merged["model_label"] == k).sum()) for k in ("granted", "denied", "unclear")}
        t = totals[court]
        entry = {**corrected_rate(t["granted"], t["denied"], t["unrecorded"], sample), "sample": sample, "totals": t}
        top = merged["wording"].value_counts().head(3).index
        entry["by_wording"] = {w: merged[merged["wording"] == w]["model_label"].value_counts().to_dict() for w in top}
        opus_path = OUT / f"opus_labels_{s}.csv"
        if opus_path.exists():
            second = pd.read_csv(opus_path, keep_default_na=False).rename(columns={"model_label": "second"})
            both = labels.merge(second, on="item_id")
            entry["second_reader"] = {"n": int(len(both)), "agree": int((both["model_label"] == both["second"]).sum())}
            agree_n += len(both)
            agree_k += int((both["model_label"] == both["second"]).sum())
        result[court] = entry
    overall = {"second_reader_n": agree_n, "second_reader_agree": agree_k,
               "second_reader_agreement": (agree_k / agree_n) if agree_n else None,
               "indicative_only": (agree_k / agree_n < 0.9) if agree_n else True}
    (OUT / "selection.json").write_text(json.dumps({"courts": result, "overall": overall}, indent=2), encoding="utf-8")
    print(f"{'court':32s} {'recorded':>8s} {'unrec.':>8s} {'decided':>7s} {'labelled-only':>13s} {'corrected':>10s}  95% interval   second reader")
    for court, e in sorted(result.items(), key=lambda kv: -kv[1]["corrected_rate"]):
        sr = e.get("second_reader")
        print(f"{court:32s} {e['totals']['granted'] + e['totals']['denied']:8,d} {e['totals']['unrecorded']:8,d} "
              f"{e['decided_share_of_unrecorded']:7.0%} {e['labelled_only_rate']:13.1%} {e['corrected_rate']:10.1%}  "
              f"{e['ci_low']:.1%} to {e['ci_high']:.1%}  {'' if not sr else str(sr['agree']) + '/' + str(sr['n'])}")
    print("second reader overall:", overall)
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    raise SystemExit({"draw": draw, "opus": opus, "score": score}.get(cmd, lambda: print(__doc__) or 2)())
