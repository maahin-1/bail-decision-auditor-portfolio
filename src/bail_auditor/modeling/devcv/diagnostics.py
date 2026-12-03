"""Descriptive leakage diagnostics that never change a fold: nearest-training-neighbour similarity of held-out cases, and related-matter
sharing across folds from fields that exist only in the raw table. They report; they do not regroup, drop or relabel anything."""
import re

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

MISSING_NAMES = {"", "nan", "none", "unknown", "not specified", "n/a", "na"}


def nearest_training_similarity(train_texts, heldout_texts) -> np.ndarray:
    """Cosine similarity of each held-out text to its nearest training text, using word 1-2 gram TF-IDF fitted on the training texts
    only (so even this diagnostic does not fit on held-out text)."""
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
    train = vec.fit_transform(list(train_texts))
    held = vec.transform(list(heldout_texts))
    sims = (held @ train.T).tocsr()
    return np.asarray(sims.max(axis=1).toarray()).ravel()


def similarity_summary(sims: np.ndarray, threshold: float) -> dict:
    q = np.quantile(sims, [0.5, 0.9, 0.99])
    return {"n": int(len(sims)), "threshold": threshold, "n_at_or_above_threshold": int((sims >= threshold).sum()),
            "share_at_or_above_threshold": float((sims >= threshold).mean()),
            "median": float(q[0]), "p90": float(q[1]), "p99": float(q[2]), "max": float(sims.max())}


def token_key_overlap(frame: pd.DataFrame, folds: pd.DataFrame) -> dict:
    """The protocol groups cases whose lower-cased, whitespace-collapsed masked text is identical. A word model sees only the word tokens
    (punctuation is dropped), so two texts that differ only in punctuation would be the same input to it. Count how many groups the
    token-level key would merge beyond the protocol's key, and how many token-level groups end up in more than one fold. Descriptive:
    it changes no fold."""
    tokens = frame["text"].map(lambda t: " ".join(re.findall(r"(?u)\b\w\w+\b", str(t).lower())))
    part = frame[["case_id", "group_id"]].assign(token_key=tokens.to_numpy()).merge(folds[["case_id", "fold"]], on="case_id")
    spans = part.groupby("token_key")["fold"].nunique()
    sizes = part.groupby("token_key")["case_id"].transform("size")
    return {"groups_under_protocol_key": int(part["group_id"].nunique()), "groups_under_word_token_key": int(part["token_key"].nunique()),
            "additional_merges_if_punctuation_were_ignored": int(part["group_id"].nunique() - part["token_key"].nunique()),
            "word_token_groups_spanning_more_than_one_fold": int((spans > 1).sum()),
            "cases_in_word_token_groups_of_more_than_one_case": int((sizes > 1).sum()),
            "note": "descriptive only; the protocol's group key (identical normalized text) is what the folds use"}


def _norm(value) -> str:
    return re.sub(r"\s+", " ", str(value)).strip().lower()


def related_matter_sharing(folds: pd.DataFrame, raw: pd.DataFrame, fields=("case_title", "accused_name")) -> dict:
    """For each raw field, how many admitted cases share its (normalized, non-missing) value with another admitted case, and how many of
    those cases have such a mate held out in a different fold. Join: unified case_id 'bail1200_<n>' = raw case_id <n>. These
    fields are noisy (common names, generic titles); the numbers describe possible related-matter leakage, they do not prove it."""
    raw = raw.assign(case_id=raw["case_id"].map(lambda n: f"bail1200_{n}"))
    joined = folds[["case_id", "fold"]].merge(raw, on="case_id", how="left", validate="one_to_one")
    out = {"joined_rows": int(joined["fold"].notna().sum()), "fields": {}}
    for field in fields:
        if field not in joined.columns:
            out["fields"][field] = {"available": False}
            continue
        key = joined[field].map(_norm)
        usable = ~key.isin(MISSING_NAMES)
        part = joined.loc[usable, ["case_id", "fold"]].assign(key=key[usable])
        sizes = part.groupby("key")["case_id"].transform("size")
        shared = part[sizes > 1]
        spans = shared.groupby("key")["fold"].nunique()
        cross = int((shared.groupby("key")["fold"].transform("nunique") > 1).sum())
        out["fields"][field] = {"available": True, "non_missing": int(usable.sum()), "shared_values": int(shared["key"].nunique()),
                                "cases_sharing_a_value": int(len(shared)), "values_spanning_more_than_one_fold": int((spans > 1).sum()),
                                "cases_with_a_mate_in_another_fold": cross}
    out["note"] = ("descriptive only; not used to build folds, never reaches a model; the table has no docket or case number, so "
                   "related orders cannot be identified reliably")
    return out
