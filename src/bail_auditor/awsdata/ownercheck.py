"""Score the owner's own review sheets: a small hand check of model-read order labels and the cross-check mismatch review.

Counts only. A person's labels take precedence over any model reader's; "unclear" is never agreement. Blank answers make a
sheet incomplete, and unknown answers are refused rather than guessed.
"""
import pandas as pd

ANSWERS = ("granted", "denied", "unclear")
VERDICTS = ("label_ok", "label_wrong", "arguable")


def agreement_by_group(sheet: pd.DataFrame, key: pd.DataFrame) -> dict:
    """sheet: item_id, human_label. key: item_id, group, model_label."""
    merged = key.merge(sheet, on="item_id", validate="one_to_one")
    answers = merged["human_label"].astype(str).str.strip().str.lower()
    bad = sorted(set(answers) - set(ANSWERS) - {""})
    if bad:
        raise ValueError(f"unrecognised answers {bad}; use granted, denied or unclear")
    blank = int((answers == "").sum())
    if blank:
        return {"status": "incomplete", "blank": blank}
    agree = answers == merged["model_label"]
    out = {}
    for group, part in merged.assign(agree=agree).groupby("group"):
        out[str(group)] = {"n": int(len(part)), "agree": int(part["agree"].sum()), "disagree": int((~part["agree"]).sum())}
    out["all"] = {"n": int(len(merged)), "agree": int(agree.sum()), "disagree": int((~agree).sum())}
    return out


def delegated_reading(groups: dict) -> dict:
    """The owner-delegated agent's hand check (amendment 2026-11-03): at least 27 of 30 overall and 9 of 10 early Jharkhand orders."""
    early_ok = groups["jharkhand_bail_2020_2021"]["agree"] >= 9
    return {"consistent": bool(groups["all"]["agree"] >= 27 and early_ok), "bail_rule_flagged": not early_ok}


def verdict_counts(sheet: pd.DataFrame) -> dict:
    """sheet: case_id, owner_verdict (label_ok, label_wrong or arguable)."""
    answers = sheet["owner_verdict"].astype(str).str.strip().str.lower()
    bad = sorted(set(answers) - set(VERDICTS) - {""})
    if bad:
        raise ValueError(f"unrecognised verdicts {bad}; use label_ok, label_wrong or arguable")
    blank = int((answers == "").sum())
    if blank:
        return {"status": "incomplete", "blank": blank}
    return {"status": "complete", "n": int(len(answers)), **{v: int((answers == v).sum()) for v in VERDICTS}}
