"""Hand check of the outcome labels (plan Task 6): a blind sheet, a separate key, and a scorer for the frozen bars.

The sheet shows only the end of each order and an empty answer column; the mapped label lives in a separate
key file. Everything is written under artifacts/ (gitignored) because the order text can carry names.
Bars (frozen 2026-10-18): each court-class at least 90% correct; overall at least 90% with a Wilson 95%
lower bound of at least 85%. An answer of "unclear" counts as not correct.
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

from bail_auditor.dashboard.lookup import wilson_interval

CLASS_BAR, OVERALL_BAR, WILSON_BAR = 0.90, 0.90, 0.85
ANSWERS = ("granted", "denied", "unclear")
_NAME = {1: "granted", 0: "denied"}


def draw_sample(table: pd.DataFrame, per_class: int = 60, seed: int = 7) -> pd.DataFrame:
    """Stratified draw: up to per_class orders for every court and class."""
    parts = [g.sample(min(len(g), per_class), random_state=seed) for _, g in table.groupby(["court", "label"])]
    return pd.concat(parts, ignore_index=True)[["court", "label", "tail"]]


def _slug(court: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", court.lower()).strip("_")


def make_files(sample: pd.DataFrame, out_dir, chars: int = 1000, seed: int = 7) -> dict:
    """One sheet and one key per court. Item order is shuffled so the classes are not listed in blocks."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for court, part in sample.groupby("court"):
        shuffled = part.sample(frac=1, random_state=seed).reset_index(drop=True)
        ids = [f"{_slug(court)}-{i + 1:03d}" for i in range(len(shuffled))]
        text = shuffled["tail"].str.replace(r"\s+", " ", regex=True).str.strip().str[-chars:]
        sheet = pd.DataFrame({"item_id": ids, "order_end": text, "human_label": ""})
        key = pd.DataFrame({"item_id": ids, "mapped": shuffled["label"].map(_NAME)})
        paths = {"sheet": out / f"sheet_{_slug(court)}.csv", "key": out / f"key_{_slug(court)}.csv"}
        sheet.to_csv(paths["sheet"], index=False, encoding="utf-8-sig")   # BOM so Excel reads non-ASCII text
        key.to_csv(paths["key"], index=False, encoding="utf-8-sig")
        files[court] = paths
    return files


def _score_court(sheet: pd.DataFrame, key: pd.DataFrame) -> dict:
    unexpected = sorted(set(sheet["item_id"]) - set(key["item_id"]))
    if unexpected:
        raise ValueError(f"{len(unexpected)} sheet items are not in the key, for example {unexpected[:3]}")
    merged = key.merge(sheet, on="item_id", how="left", validate="one_to_one")      # the key defines the expected items
    missing = int(merged["human_label"].isna().sum())
    answers = merged["human_label"].fillna("").astype(str).str.strip().str.lower()
    blank = int((answers == "").sum())
    bad = sorted(set(answers) - set(ANSWERS) - {""})
    if bad:
        raise ValueError(f"unrecognised answers {bad}; use granted, denied or unclear")
    base = {"n": int(len(merged)), "blank": blank, "missing": missing}
    if blank:
        return {**base, "status": "incomplete"}
    correct = answers == merged["mapped"]
    classes = {}
    for name in ("granted", "denied"):
        mask = (merged["mapped"] == name).to_numpy()
        classes[name] = {"n": int(mask.sum()), "correct": int(correct[mask].sum()),
                         "accuracy": float(correct[mask].mean()) if mask.any() else None}
    passed = all(c["accuracy"] is not None and c["accuracy"] >= CLASS_BAR for c in classes.values())
    return {**base, "correct": int(correct.sum()), "unclear": int((answers == "unclear").sum()),
            "wrong": int((~correct & (answers != "unclear")).sum()), "accuracy": float(correct.mean()),
            "classes": classes, "status": "pass" if passed else "fail"}


def score_sheets(files: dict) -> dict:
    courts = {c: _score_court(pd.read_csv(f["sheet"], keep_default_na=False, encoding="utf-8-sig"),
                         pd.read_csv(f["key"], keep_default_na=False, encoding="utf-8-sig"))
              for c, f in files.items()}
    done = [r for r in courts.values() if r["status"] != "incomplete"]
    n, k = sum(r["n"] for r in done), sum(r["correct"] for r in done)
    overall = {"n": n, "correct": k}
    if n:
        low, high = wilson_interval(k, n)
        overall |= {"accuracy": k / n, "wilson_low": low, "wilson_high": high,
                    "meets_overall_bar": bool(k / n >= OVERALL_BAR and low >= WILSON_BAR)}
    return {"courts": courts, "overall": overall, "bars": {"class": CLASS_BAR, "overall": OVERALL_BAR, "wilson_low": WILSON_BAR}}
