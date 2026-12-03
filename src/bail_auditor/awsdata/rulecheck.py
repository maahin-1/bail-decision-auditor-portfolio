"""Score the fresh-sample check of a candidate wording rule (spec amendment 2026-11-02, Jharkhand "Bail").

The rule says every order with one disposal wording is labelled granted. It is adopted only if all four bars hold on
the final reader labels of a fresh random sample. Counts and flags in, counts and flags out; no case data.
"""
from collections import Counter

from ..dashboard.lookup import wilson_interval

ANSWERS = ("granted", "denied", "unclear")
MIN_SHARE, MIN_WILSON, MAX_DENIED, MIN_SECOND, SECOND_N = 0.95, 0.90, 2, 18, 20


def score_rule_check(final_labels, second_agree: int, second_n: int) -> dict:
    """final_labels: the final label of each sampled order (the second reader's label where it re-read the item).
    second_agree, second_n: the second reader's agreement on the 20 randomly drawn items first labelled granted."""
    labels = [str(x).strip().lower() for x in final_labels]
    if not labels:
        raise ValueError("no labels to score")
    bad = sorted(set(labels) - set(ANSWERS))
    if bad:
        raise ValueError(f"unrecognised label {bad}; use granted, denied or unclear")
    if second_n != SECOND_N or not 0 <= second_agree <= second_n:
        raise ValueError(f"the second reader must re-read exactly {SECOND_N} random granted items")
    count = Counter(labels)
    n, granted, denied = len(labels), count["granted"], count["denied"]
    low, _ = wilson_interval(granted, n)
    bars = {"share_at_least_95": granted / n >= MIN_SHARE, "wilson_low_at_least_90": low >= MIN_WILSON,
            "denied_at_most_2": denied <= MAX_DENIED, "second_reader_at_least_18_of_20": second_agree >= MIN_SECOND}
    return {"n": n, "granted": granted, "denied": denied, "unclear": count["unclear"], "share_granted": granted / n,
            "wilson_low": float(low), "second_reader": {"n": second_n, "agree": second_agree}, "bars": bars,
            "adopted": all(bars.values())}
