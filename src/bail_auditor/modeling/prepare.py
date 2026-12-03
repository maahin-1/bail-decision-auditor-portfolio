import re

import pandas as pd

REQUIRED_COLUMNS = ["case_id", "source_dataset", "fact_summary", "outcome"]

# Wording that states how the bail application was decided. Many fact summaries
# contain it (measured on the unified dataset (2026-10-03): 14-27% of fact
# summaries, by source and outcome); the model must learn from facts, not from
# the outcome restated in the text.
# Only literal alternatives with single optional words: no nested or unbounded
# repetition, so matching stays linear (an earlier regex hung on adversarial input).
_DECIDED = "granted|allowed|denied|rejected|refused|dismissed"
_DECIDING = "granting|allowing|denying|rejecting|refusing|dismissing"
_BAIL = r"(?:(?:anticipatory|regular|interim) )?bail"
OUTCOME_PHRASE_PATTERN = re.compile(
    r"\b(?:"
    rf"bail (?:(?:application|petition|plea|prayer) )?(?:(?:is|was|stands) )?(?:hereby )?(?:{_DECIDED})|"
    rf"(?:petition|application|plea|prayer)(?: for bail)? (?:(?:is|was|stands) )?(?:hereby )?(?:{_DECIDED})|"
    rf"(?:{_DECIDED}|{_DECIDING}) (?:(?:the|him|her) )?{_BAIL}|"
    rf"(?:grant|denial|refusal|rejection|dismissal) of (?:the )?{_BAIL}|"
    r"(?:enlarged|released) on bail"
    r")\b",
    re.IGNORECASE,
)


def _as_text(text) -> str:
    return "" if pd.isna(text) else str(text)


def mask_outcome_phrases(text) -> str:
    masked = OUTCOME_PHRASE_PATTERN.sub(" ", _as_text(text))
    return re.sub(r"\s+", " ", masked).strip()


def _grouping_key(text) -> str:
    return re.sub(r"\s+", " ", _as_text(text)).strip().lower()


grouping_key = _grouping_key  # public name: two cases with the same key have identical normalized model input


VALIDATED, HISTORICAL = "validated", "historical"
MODES = (VALIDATED, HISTORICAL)


def build_model_frame(unified: pd.DataFrame, *, mode: str) -> pd.DataFrame:
    """Model input frame. `mode` is required: there is no default, so no entry point can reach quarantined targets by omission.

    "validated" (every new experiment): the table must carry bail_target_status (ingestion.target_status). Rows whose bail target
    is quarantined (ILDC's inferred bail outcome) are left out, the label comes from bail_target, never from the loader's inferred
    outcome, and the counts removed are kept in frame.attrs["target_policy"] so a report can state them.
    "historical" (reproducing an earlier result only): the table is used as it is, including ILDC's inferred targets, and
    frame.attrs["target_policy"] says so. It never makes a result valid evidence.
    """
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, got {mode!r}")
    missing = [c for c in REQUIRED_COLUMNS if c not in unified.columns]
    if missing:
        raise ValueError(f"unified frame missing required columns: {missing}")
    policy = {"mode": mode}
    if mode == VALIDATED:
        from ..ingestion.target_status import validated_rows
        unified, counts = validated_rows(unified)
        unified = unified.assign(outcome=unified["bail_target"])
        policy.update(counts)
    else:
        policy["note"] = "historical reproduction: ILDC inferred bail targets are included as in the original run; not valid evidence"
    if not unified["case_id"].is_unique:
        raise ValueError("case_id must be unique; run deduplicate_cases first")
    bad = set(unified["outcome"]) - {"bail_granted", "bail_denied"}
    if bad:
        raise ValueError(f"unexpected outcome values: {sorted(bad)}")

    frame = pd.DataFrame(
        {
            "case_id": unified["case_id"].to_numpy(),
            "source_dataset": unified["source_dataset"].to_numpy(),
            "text": unified["fact_summary"].map(mask_outcome_phrases).to_numpy(),
            "label": (unified["outcome"] == "bail_granted").astype(int).to_numpy(),
        }
    )
    # Cases with identical model input (masked text) are one unit: they must never straddle splits.
    frame["group_id"], _ = pd.factorize(frame["text"].map(_grouping_key), sort=True)
    frame["stratum"] = frame["source_dataset"] + "|" + frame["label"].astype(str)
    frame.attrs["target_policy"] = policy
    return frame
