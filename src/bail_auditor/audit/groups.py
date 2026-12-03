import numpy as np
import pandas as pd

from .tiers import case_tier


def _clean(series):
    return series.astype("string").str.strip()


def main_groups(df):
    return (_clean(df["crime_type"]) + " | " + _clean(df["bail_type"])).astype(object)


def tier_groups(df):
    tiers = df["offense_sections"].map(case_tier)
    bail = _clean(df["bail_type"])
    return pd.Series(
        [f"{t} | {b}" if pd.notna(t) else None for t, b in zip(tiers, bail)], index=df.index, dtype=object
    )


def _prior(value):
    text = "" if value is None or value is pd.NA or (isinstance(value, float) and np.isnan(value)) else str(value).strip().lower()
    return {"yes": "Yes", "no": "No"}.get(text, "Unknown")


def history_groups(df):
    prior = df["prior_cases"].map(_prior)
    return (main_groups(df) + " | prior:" + prior).astype(object)


def group_overview(df, groups, cfg):
    """Descriptive per-group counts. `df` must carry `outcome_bin` (1 = granted) and `region`."""
    frame = pd.DataFrame({"group": groups.to_numpy(), "y": df["outcome_bin"].to_numpy(), "region": df["region"].to_numpy()})
    frame = frame[frame["group"].notna()]
    out = frame.groupby("group").agg(n=("y", "size"), grants=("y", "sum"), regions=("region", "nunique")).reset_index()
    out["denials"] = out["n"] - out["grants"]
    out["status"] = np.where(out["n"] >= cfg.min_group_cases, "ok", "insufficient data")
    out["grant_rate"] = np.where(out["status"] == "ok", out["grants"] / out["n"], np.nan)
    return out[["group", "n", "grants", "denials", "grant_rate", "regions", "status"]]
