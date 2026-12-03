"""Outcome-blind comparison of three 'principal offense' grouping definitions.

Exploratory (Phase 3 design input). NEVER reads the outcome column: the options are
judged only on coverage, independence and text homogeneity, so the choice cannot be
steered by which definition shows the most inconsistency.
"""
import argparse
import itertools
import re

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

MIN_GROUP = 5  # TRD 4.4 minimum cluster size
MIN_COURTS = 2  # a cross-court comparison needs at least two courts

# Fixed before any analysis. Auxiliary / abetment-type sections never define the offense.
AUXILIARY = {"34", "107", "108", "109", "114", "120B", "149", "201", "212", "216", "511"}
# Severity order, most serious first (rough IPC max-punishment order). Unlisted
# substantive sections rank below all of these, most frequent first.
SEVERITY = [
    "302", "396", "364A", "376D", "376", "304B", "307", "395", "397", "392", "394",
    "363", "364", "365", "366A", "366", "370", "326", "386", "387", "384", "306",
    "467", "420", "468", "471", "419", "406", "409", "411", "379", "498A", "354A",
    "354", "452", "324", "325", "323", "506", "504", "341", "342",
]


def parse_sections(cell):
    """IPC section bases only (CrPC is procedural, not an offense). '506(2)' -> '506'.

    Bail1200 lists bare numbers with no Act; assumption: a bare number is IPC iff it is
    within the IPC range 1-511. ILDC names the Act explicitly; only 'IPC' is kept.
    """
    out = []
    for part in str(cell if isinstance(cell, str) else "").split(";"):
        m = re.match(r"^\s*(\d+)([A-Za-z]?)(?:\(\w+\))?\s*(IPC)?\s*$", part)
        if m and 1 <= int(m.group(1)) <= 511:
            out.append(m.group(1) + m.group(2).upper())
    return sorted(set(out))


def substantive(secs):
    return [s for s in secs if s not in AUXILIARY]


def make_rank(all_secs):
    freq = pd.Series([s for l in all_secs for s in l]).value_counts()
    rest = [s for s in freq.index if s not in SEVERITY]  # frequency order, deterministic
    order = SEVERITY + sorted(rest, key=lambda s: (-freq[s], s))
    return {s: i for i, s in enumerate(order)}


def option_a(secs, rank):
    return [min(secs, key=lambda s: rank[s])] if secs else []


def option_b(secs, rank):
    return [" + ".join(sorted(secs))] if secs else []


def option_c(secs, rank):
    return list(secs)


def evaluate(name, assign, df, X):
    rows = []  # (case_idx, group)
    for i, groups in enumerate(assign):
        rows += [(i, g) for g in groups]
    m = pd.DataFrame(rows, columns=["i", "g"])
    m["court"] = df.court.values[m.i]
    covered = m.i.nunique()
    stats = m.groupby("g").agg(n=("i", "size"), courts=("court", "nunique"))
    ok_groups = stats[(stats.n >= MIN_GROUP) & (stats.courts >= MIN_COURTS)].index
    usable_cases = m[m.g.isin(ok_groups)].i.nunique()
    # homogeneity: mean within-group pairwise cosine / mean cosine over all case pairs
    within, npairs = 0.0, 0
    for g in ok_groups:
        idx = m.i[m.g == g].values
        S = (X[idx] @ X[idx].T).toarray()
        k = len(idx)
        within += (S.sum() - np.trace(S)) / 2
        npairs += k * (k - 1) // 2
    G = (X @ X.T).toarray()
    n = G.shape[0]
    base = (G.sum() - np.trace(G)) / (n * (n - 1))
    hom = (within / npairs) / base if npairs else float("nan")
    return {
        "option": name,
        "groups": len(stats),
        "groups_usable": len(ok_groups),
        "cases_assigned": covered,
        "cases_usable": usable_cases,
        "usable_share": round(usable_cases / len(df), 3),
        "memberships_per_assigned_case": round(len(m) / covered, 2),
        "homogeneity_lift": round(hom, 3),
        "largest_group": int(stats.n.max()),
        "median_usable_group": float(stats.loc[ok_groups].n.median()) if len(ok_groups) else 0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="data/processed/unified_cases.csv")
    args = ap.parse_args()
    df = pd.read_csv(args.csv).drop(columns=["outcome"])  # outcome-blind by construction
    secs = df.offense_sections.map(parse_sections).map(substantive)
    rank = make_rank(secs)
    text = df.fact_summary.fillna("").str.lower().map(lambda t: re.sub(r"\d+\w*", " ", t))
    X = TfidfVectorizer(stop_words="english", min_df=2, sublinear_tf=True).fit_transform(text)
    print(f"cases={len(df)} with>=1 substantive IPC section={int((secs.map(len) > 0).sum())}")
    res = [
        evaluate("A most-serious", [option_a(s, rank) for s in secs], df, X),
        evaluate("B exact-set", [option_b(s, rank) for s in secs], df, X),
        evaluate("C multi-member", [option_c(s, rank) for s in secs], df, X),
    ]
    print(pd.DataFrame(res).set_index("option").T.to_string())


if __name__ == "__main__":
    main()
