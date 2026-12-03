"""Wider hand-check sheets: map a sheet item back to its order and cut a longer ending from the order PDF.

Sheets show only the last 1,000 characters. To widen them without changing which orders are checked, the sheet
ending is matched to the stored order tail of the same court; the match must be unique or the item is reported
as unmatched, never guessed.
"""
import re

import pandas as pd


def _collapse(text) -> str:
    return re.sub(r"\s+", " ", text).strip() if isinstance(text, str) else ""


def find_row(order_end: str, frame: pd.DataFrame, court: str):
    """Index of the one row of `frame` (columns court, tail) in this court whose tail ends with order_end, else None."""
    needle = _collapse(order_end)
    if not needle:
        return None
    hits = [i for i, (c, t) in zip(frame.index, zip(frame["court"], frame["tail"])) if c == court and _collapse(t).endswith(needle)]
    return hits[0] if len(hits) == 1 else None


def wide_text(text, chars: int = 3000) -> str:
    return _collapse(text)[-chars:]
