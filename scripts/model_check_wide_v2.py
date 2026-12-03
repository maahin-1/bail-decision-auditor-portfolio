"""Score the full-ending model reading and build the owner's blind spot-check sheets (spec amendment 2026-10-27).

  python scripts/model_check_wide_v2.py score   reader labels vs mapped labels, same scorer and bars as the hand check
  python scripts/model_check_wide_v2.py sheets  spot-check sheets for the owner: every item where reader and mapped
                                                label differ plus 20 random agreed items per court (seed 20261027)
  python scripts/model_check_wide_v2.py spotscore  score the owner's filled spot-check sheets (validated or not)
  python scripts/model_check_wide_v2.py spotscore-model  score the second (Opus) reader's labels: "model-validated
                                                (owner-delegated)" or "not validated"; never hand-checked

Writes only under artifacts/awsdata/model_check_wide/. The score is MODEL-READ and never counts as hand-checked; it
cannot open any gate. Spot-check sheets contain order text and show neither label; keys are written separately.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.handcheck import score_sheets  # noqa: E402
from bail_auditor.awsdata.spotcheck import score_spot  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"
OUT = AW / "model_check_wide"
SPOT = OUT / "spotcheck"
NAMES = {"allahabad_high_court": "Allahabad High Court", "high_court_of_kerala": "High Court of Kerala",
         "high_court_of_uttarakhand": "High Court of Uttarakhand", "bombay_high_court": "Bombay High Court",
         "gauhati_high_court": "Gauhati High Court", "high_court_of_himachal_pradesh": "High Court of Himachal Pradesh",
         "high_court_of_jharkhand": "High Court of Jharkhand", "orissa_high_court": "Orissa High Court"}
SEED, N_AGREED = 20261027, 20


def _joined(slug: str) -> pd.DataFrame:
    wide = pd.read_csv(OUT / f"sheet_{slug}.csv", keep_default_na=False, encoding="utf-8-sig")
    key = pd.read_csv(AW / "handcheck" / f"key_{slug}.csv", keep_default_na=False, encoding="utf-8-sig")
    reader = pd.read_csv(OUT / f"labels_{slug}.csv", keep_default_na=False)
    return wide.merge(key, on="item_id", validate="one_to_one").merge(reader, on="item_id", validate="one_to_one")


def score() -> int:
    files = {}
    for slug, court in NAMES.items():
        if not (OUT / f"labels_{slug}.csv").exists():
            continue
        frame = _joined(slug)
        copy = OUT / f"scored_{slug}.csv"
        pd.DataFrame({"item_id": frame["item_id"], "order_end": "", "human_label": frame["model_label"]}).to_csv(copy, index=False, encoding="utf-8-sig")
        files[court] = {"sheet": copy, "key": AW / "handcheck" / f"key_{slug}.csv"}
    result = score_sheets(files)
    result["note"] = "MODEL-READ (full ending), not hand-checked. Status 'pass' here means 'model-read, spot-check pending'."
    (OUT / "score.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    for court, r in result["courts"].items():
        classes = r.get("classes", {})
        print(f"{court:28s} {r['status']:10s} acc {r.get('accuracy', float('nan')):.3f} "
              + " ".join(f"{k} {v['correct']}/{v['n']}" for k, v in classes.items()) + f" unclear {r.get('unclear', 0)} wrong {r.get('wrong', 0)}")
    print("overall", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in result["overall"].items()})
    return 0


def sheets() -> int:
    SPOT.mkdir(parents=True, exist_ok=True)
    for slug, court in NAMES.items():
        if not (OUT / f"labels_{slug}.csv").exists() or (SPOT / f"sheet_{slug}.csv").exists():
            continue                      # no reader labels yet, or sheets already made (never overwrite the owner's)
        frame = _joined(slug)
        differ = frame[frame["model_label"] != frame["mapped"]]
        agreed = frame[frame["model_label"] == frame["mapped"]]
        picked = pd.concat([differ, agreed.sample(min(N_AGREED, len(agreed)), random_state=SEED)]).sample(frac=1, random_state=SEED)
        pd.DataFrame({"item_id": picked["item_id"], "order_end_wide": picked["order_end_wide"], "human_label": ""}).to_csv(
            SPOT / f"sheet_{slug}.csv", index=False, encoding="utf-8-sig")
        picked.assign(kind=["differ" if i in set(differ["item_id"]) else "agreed" for i in picked["item_id"]])[
            ["item_id", "mapped", "model_label", "kind"]].to_csv(SPOT / f"key_{slug}.csv", index=False, encoding="utf-8-sig")
        print(f"{court}: {len(picked)} items for you ({len(differ)} differ, {len(picked) - len(differ)} random agreed)")
    return 0


def spotscore() -> int:
    result = {}
    for slug, court in NAMES.items():
        if not (SPOT / f"sheet_{slug}.csv").exists():
            continue
        sheet = pd.read_csv(SPOT / f"sheet_{slug}.csv", keep_default_na=False, encoding="utf-8-sig")
        key = pd.read_csv(SPOT / f"key_{slug}.csv", keep_default_na=False, encoding="utf-8-sig")
        full = pd.read_csv(AW / "handcheck" / f"key_{slug}.csv", keep_default_na=False, encoding="utf-8-sig")
        result[court] = score_spot(sheet, key, full["mapped"].value_counts().to_dict())
        print(f"{court:28s} {result[court]['status']:14s}", {k: v for k, v in result[court].items() if k in ("agreed", "differ", "blank")},
              {k: round(v["accuracy"], 3) for k, v in result[court].get("classes", {}).items()})
    (OUT / "spotscore.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0


def spotscore_model() -> int:
    """Score the second (Opus) reader's labels on the spot-check items. Owner-delegated; never 'validated'."""
    result = {}
    for slug, court in NAMES.items():
        if not (SPOT / f"opus_labels_{slug}.csv").exists():
            continue
        key = pd.read_csv(SPOT / f"key_{slug}.csv", keep_default_na=False, encoding="utf-8-sig")
        reader = pd.read_csv(SPOT / f"opus_labels_{slug}.csv", keep_default_na=False)
        sheet = pd.DataFrame({"item_id": key["item_id"], "human_label": key["item_id"].map(dict(zip(reader["item_id"], reader["model_label"]))).fillna("")})
        full = pd.read_csv(AW / "handcheck" / f"key_{slug}.csv", keep_default_na=False, encoding="utf-8-sig")
        scored = score_spot(sheet, key, full["mapped"].value_counts().to_dict())
        scored["status"] = {"validated": "model-validated (owner-delegated)", "not_validated": "not validated"}.get(scored["status"], scored["status"])
        result[court] = scored
        print(f"{court:28s} {scored['status']:34s}", {k: v for k, v in scored.items() if k in ("agreed", "differ", "blank")},
              {k: round(v["accuracy"], 3) for k, v in scored.get("classes", {}).items()})
    result["note"] = "Second MODEL reader (Opus), owner-delegated. No human read these orders. Not hand-checked."
    (OUT / "spotscore_model.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0


def main(argv=None) -> int:
    command = (argv or sys.argv[1:] or [""])[0]
    commands = {"score": score, "sheets": sheets, "spotscore": spotscore, "spotscore-model": spotscore_model}
    if command not in commands:
        print(__doc__)
        return 2
    return commands[command]()


if __name__ == "__main__":
    raise SystemExit(main())
