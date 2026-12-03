"""Add recovered outcome labels to the court-typed ones, only for courts whose hand check passed.

Every row carries label_source ("court_typed" or "recovered") so the two are never mixed silently. A court that
did not pass, or whose sheet is incomplete, contributes nothing recovered.
"""
import pandas as pd


def passed_courts(score: dict) -> list[str]:
    return sorted(court for court, result in score.get("courts", {}).items() if result.get("status") == "pass")


def combine(base: pd.DataFrame, recovered: pd.DataFrame, passed: list[str]) -> pd.DataFrame:
    if recovered["mapped"].isna().any():
        raise ValueError("recovered rows must all carry a label")
    base = base.assign(label_source="court_typed")
    extra = recovered[recovered["court"].isin(passed) & ~recovered["cnr"].isin(base["cnr"])]
    return pd.concat([base, extra.assign(label_source="recovered")], ignore_index=True)
