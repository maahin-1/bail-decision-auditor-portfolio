"""Score the owner's spot-check of the full-ending model reading (spec amendment 2026-10-27).

Items are every one where the reader and the mapped label differ (kind "differ") plus a random draw of items where
they agree (kind "agreed"). A court is "validated" only if (1) the owner agrees with the label on at least
AGREED_MIN of the agreed items and (2) with the owner's label as truth on every reviewed item (differing and agreed;
the mapped label on every unchecked item) each class still reaches CLASS_BAR. "unclear" from the owner is never
agreement. Blank or missing answers make the sheet incomplete; an answer for an item not in the key is refused.
"""
import pandas as pd

ANSWERS = ("granted", "denied", "unclear")
AGREED_MIN, CLASS_BAR = 18, 0.90


def score_spot(sheet: pd.DataFrame, key: pd.DataFrame, class_n: dict) -> dict:
    unexpected = sorted(set(sheet["item_id"]) - set(key["item_id"]))
    if unexpected:
        raise ValueError(f"{len(unexpected)} sheet items are not in the key, for example {unexpected[:3]}")
    merged = key.merge(sheet, on="item_id", how="left", validate="one_to_one")      # the key defines the expected items
    missing = int(merged["human_label"].isna().sum())
    answers = merged["human_label"].fillna("").astype(str).str.strip().str.lower()
    bad = sorted(set(answers) - set(ANSWERS) - {""})
    if bad:
        raise ValueError(f"unrecognised answers {bad}; use granted, denied or unclear")
    blank = int((answers == "").sum())
    if blank:
        return {"n": int(len(merged)), "blank": blank, "missing": missing, "status": "incomplete"}
    agreed = merged["kind"] == "agreed"
    owner_agrees = int((answers[agreed] == merged.loc[agreed, "mapped"]).sum())
    reviewed = merged.assign(owner=answers)
    classes = {}
    for name, n in class_n.items():
        # every reviewed item counts: a label the owner rejects is wrong whether or not the reader disagreed with it
        wrong = int(((reviewed["mapped"] == name) & (reviewed["owner"] != name)).sum())
        classes[name] = {"n": n, "wrong": wrong, "accuracy": (n - wrong) / n}
    passed = owner_agrees >= AGREED_MIN and all(c["accuracy"] >= CLASS_BAR for c in classes.values())
    return {"n": int(len(merged)), "blank": 0, "agreed": {"n": int(agreed.sum()), "owner_agrees": owner_agrees},
            "differ": {"n": int((~agreed).sum())}, "classes": classes,
            "status": "validated" if passed else "not_validated"}
