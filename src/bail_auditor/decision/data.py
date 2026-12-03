"""Experiment frame and the minimal Colab export (design spec 2026-10-17 section 2)."""
import pandas as pd

from ..modeling.config import Phase2Config
from ..modeling.prepare import build_model_frame
from ..modeling.splits import SPLIT_NAMES, make_splits

EXPORT_COLUMNS = ("case_id", "source_dataset", "split", "text", "label")
QUESTION_ID = "granted"
QUESTION_TEXT = "Did the court grant bail to the applicant?"


def build_experiment_frame(unified: pd.DataFrame, cfg: Phase2Config = Phase2Config(), *, mode: str) -> pd.DataFrame:
    """Masked texts with the same group-aware stratified splits as Phase 2. `mode` is required (see modeling.prepare)."""
    frame = build_model_frame(unified, mode=mode)
    policy = frame.attrs["target_policy"]
    splits = make_splits(frame, cfg.val_fraction, cfg.test_fraction, cfg.split_seed)
    out = pd.concat([splits[name].assign(split=name) for name in SPLIT_NAMES], ignore_index=True)
    out = out[list(EXPORT_COLUMNS)]
    out.attrs["target_policy"] = policy
    return out


def export_columns_only(frame: pd.DataFrame) -> pd.DataFrame:
    """Exactly the five export columns, in order; anything else is a bug, not something to drop quietly."""
    missing = [c for c in EXPORT_COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"export frame missing columns: {missing}")
    return frame[list(EXPORT_COLUMNS)].copy()


def load_experiment_csv(path) -> pd.DataFrame:
    frame = pd.read_csv(path, keep_default_na=False)
    if list(frame.columns) != list(EXPORT_COLUMNS):
        raise ValueError(f"unexpected columns in {path}: {list(frame.columns)}")
    if set(frame["split"]) != set(SPLIT_NAMES) or not frame["label"].isin([0, 1]).all():
        raise ValueError("splits must be train/val/test and labels 0/1")
    return frame


def split_frames(frame: pd.DataFrame):
    return tuple(frame[frame["split"] == name].reset_index(drop=True) for name in SPLIT_NAMES)


def jsonl_rows(frame: pd.DataFrame) -> list:
    """One decision-model training row per case: a yes/no question with a hard label."""
    return [
        {"state": str(r.text), "questions": {QUESTION_ID: {"type": "noul", "instructions": QUESTION_TEXT}},
         "expected": {QUESTION_ID: bool(r.label)}}
        for r in frame.itertuples(index=False)
    ]
