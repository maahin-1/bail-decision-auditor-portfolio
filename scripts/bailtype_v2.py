"""Text-based bail type for courts whose case-type prefix mixes regular and anticipatory bail (spec amendment
2026-10-27).

  python scripts/bailtype_v2.py validate A|B   precision of rule A (strict) or B (lenient) where the prefix gives the true type
  python scripts/bailtype_v2.py apply          re-type Kerala's and Himachal Pradesh's sampled orders with both rules (refuses unless both passed)
  python scripts/bailtype_v2.py apply-rajasthan  the same for Rajasthan, only once its labels are model-validated (amendment 2026-11-03)

Outputs under artifacts/awsdata/ (gitignored). No order text is stored; prints counts only.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata.baitype import lenient_bail_type, text_bail_type  # noqa: E402
from bail_auditor.awsdata.pdfs import pdf_edges  # noqa: E402

AW = ROOT / "artifacts" / "awsdata"
PDF = ROOT / "data" / "raw" / "aws_hc" / "pdf_sample"
CONTROLS = ["Allahabad High Court", "High Court of Uttarakhand", "High Court of Jharkhand"]
RAJASTHAN = "High Court Of Rajasthan"
TARGETS = ["High Court of Kerala", "High Court of Himachal Pradesh"]   # prefix mixes both bail types; HP added 2026-10-28 once model-validated
PRECISION_BAR, PER_TYPE = 0.98, 300
RULES = {"A": (text_bail_type, 11), "B": (lenient_bail_type, 12)}   # rule, validation seed (fixed in the spec)


def result_path(rule):
    return AW / f"bailtype_validation_{rule}.json"


def read(args):
    path, rule = args
    return RULES[rule][0](pdf_edges(Path(path), first=2, last=0))


def _frame(features: pd.DataFrame) -> pd.DataFrame:
    links = pd.read_parquet(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet", columns=["cnr", "decided", "pdf_link"])
    merged = features.merge(links, on=["cnr", "decided"]).drop_duplicates(["cnr", "decided"])
    merged = merged.assign(path=[str(PDF / str(link).rsplit("/", 1)[-1]) for link in merged["pdf_link"]])
    return merged[[Path(p).exists() for p in merged["path"]]]


def validate(rule="A") -> int:
    seed = RULES[rule][1]
    feats = pd.read_parquet(AW / "features_v2.parquet", columns=["cnr", "court", "bail_type", "decided"])
    feats = _frame(feats[feats["court"].isin(CONTROLS)])
    sample = pd.concat([g.sample(min(PER_TYPE, len(g)), random_state=seed) for _, g in feats.groupby(["court", "bail_type"])], ignore_index=True)
    with ProcessPoolExecutor(6) as pool:
        sample["read"] = list(pool.map(read, [(p, rule) for p in sample["path"]], chunksize=20))
    per_court = {}
    for court, g in sample.groupby("court"):
        per_court[court] = {"n": int(len(g)), "unknown_share": round(float(g["read"].isna().mean()), 3)}
    called = sample[sample["read"].notna()]
    precision = {label: {"called": int((called["read"] == label).sum()),
                         "correct": int(((called["read"] == label) & (called["bail_type"] == label)).sum())} for label in ("regular", "anticipatory")}
    for value in precision.values():
        value["precision"] = round(value["correct"] / value["called"], 4) if value["called"] else None
    passed = all(v["precision"] is not None and v["precision"] >= PRECISION_BAR for v in precision.values())
    result = {"rule": rule, "seed": seed, "bar": PRECISION_BAR, "per_court": per_court, "pooled": precision, "passed": bool(passed),
              "unknown_share": round(float(sample["read"].isna().mean()), 3)}
    result_path(rule).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


def _apply(targets, out_name) -> int:
    for rule in ("A", "B"):
        path = result_path(rule)
        if not path.exists() or not json.loads(path.read_text(encoding="utf-8")).get("passed"):
            print(f"REFUSED: rule {rule} has not met its validation bar (or was not run); nothing is re-typed", file=sys.stderr)
            return 2
    feats = pd.read_parquet(AW / "features_v2.parquet")
    typed = _frame(feats[feats["court"].isin(targets)][["cnr", "court", "decided"]])
    with ProcessPoolExecutor(6) as pool:
        for rule, column in (("A", "bail_type_a"), ("B", "bail_type_b")):
            typed[column] = list(pool.map(read, [(p, rule) for p in typed["path"]], chunksize=20))
    out = typed[["cnr", "court", "decided", "bail_type_a", "bail_type_b"]]
    out.to_parquet(AW / out_name, index=False)
    print("re-typed orders read:", len(out))
    for court, g in out.groupby("court"):
        for column in ("bail_type_a", "bail_type_b"):
            print(court, column, g[column].fillna("unknown").value_counts().to_dict())
    return 0


def apply() -> int:
    return _apply(TARGETS, "retyped_bailtype.parquet")


def apply_rajasthan() -> int:
    """Rajasthan (amendment 2026-11-03): only once its labels are model-validated; kept in its own file so the orders page is unchanged."""
    check = AW / "rajasthan_check"
    try:
        score = json.loads((check / "score.json").read_text(encoding="utf-8"))["courts"][RAJASTHAN]["status"]
        spot = json.loads((check / "spotscore_model.json").read_text(encoding="utf-8"))["status"]
    except (OSError, KeyError, ValueError):
        print("REFUSED: the Rajasthan label check has not been scored", file=sys.stderr)
        return 2
    if score != "pass" or spot != "model-validated (owner-delegated)":
        print(f"REFUSED: Rajasthan is not model-validated (reader {score}, second reader {spot}); it is not re-typed", file=sys.stderr)
        return 2
    return _apply([RAJASTHAN], "retyped_bailtype_rajasthan.parquet")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "validate" and len(sys.argv) > 2 and sys.argv[2] in RULES:
        raise SystemExit(validate(sys.argv[2]))
    raise SystemExit({"apply": apply, "apply-rajasthan": apply_rajasthan}.get(cmd, lambda: print(__doc__) or 2)())
