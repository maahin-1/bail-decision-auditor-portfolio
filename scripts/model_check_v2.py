"""Model check of outcome labels (NOT the hand check).

A model reads the blind sheets and writes labels to artifacts/awsdata/model_check/labels_<court>.csv. This script scores
those labels against the answer keys with the same scorer and bars as the hand check, but writes only to
artifacts/awsdata/model_check/score.json. It never touches the real sheets or handcheck_recovered/score.json, so it
cannot unlock `recovered_features_v2.py combine`. The frozen bars call for a hand check; this is a signal, not a pass.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.handcheck import score_sheets  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"
OUT = AW / "model_check"
SETS = {"handcheck": ["allahabad_high_court", "high_court_of_kerala", "high_court_of_uttarakhand"],
        "handcheck_recovered": ["bombay_high_court", "gauhati_high_court", "orissa_high_court"]}
NAMES = {"allahabad_high_court": "Allahabad High Court", "high_court_of_kerala": "High Court of Kerala",
         "high_court_of_uttarakhand": "High Court of Uttarakhand", "bombay_high_court": "Bombay High Court",
         "gauhati_high_court": "Gauhati High Court", "orissa_high_court": "Orissa High Court"}


def main() -> int:
    result = {}
    for folder, slugs in SETS.items():
        files = {}
        for slug in slugs:
            labels = OUT / f"labels_{slug}.csv"
            if not labels.exists():
                print("missing", labels.name, file=sys.stderr)
                continue
            sheet = pd.read_csv(AW / folder / f"sheet_{slug}.csv", keep_default_na=False, encoding="utf-8-sig")
            model = pd.read_csv(labels, keep_default_na=False)
            sheet["human_label"] = sheet["item_id"].map(dict(zip(model["item_id"], model["model_label"]))).fillna("")
            copy = OUT / f"scored_{slug}.csv"
            sheet.to_csv(copy, index=False, encoding="utf-8-sig")
            files[NAMES[slug]] = {"sheet": copy, "key": AW / folder / f"key_{slug}.csv"}
        if files:
            result[folder] = score_sheets(files)
    result["note"] = "MODEL CHECK, not the hand check. Does not satisfy the frozen bars; unlocks nothing."
    (OUT / "score.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    for folder, part in result.items():
        if folder == "note":
            continue
        print(folder)
        for court, r in part["courts"].items():
            classes = r.get("classes", {})
            print(f"  {court:28s} {r['status']:10s} acc {r.get('accuracy', float('nan')):.3f} "
                  + " ".join(f"{k} {v['correct']}/{v['n']}" for k, v in classes.items()) + f" unclear {r.get('unclear', 0)} wrong {r.get('wrong', 0)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
