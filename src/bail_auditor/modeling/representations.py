import math
import re
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer

from .prepare import mask_outcome_phrases
from .sections import mask_section_mentions

_TOLERANCE = 1e-9


@dataclass(frozen=True)
class RepresentationConfig:
    model_name: str = "law-ai/InLegalBERT"
    model_revision: Optional[str] = None
    max_length: int = 512
    batch_size: int = 16
    svd_components: int = 256
    svd_seed: int = 7
    k_neighbours: int = 10
    # Pre-registered BEFORE any outcome analysis (plan 2026-10-06); do not tune.
    min_section_lift: float = 2.0
    prefer_base_margin: float = 0.1


def representation_text(raw) -> str:
    return mask_section_mentions(mask_outcome_phrases(raw))


def _group_key(text) -> str:
    if text is None or (not isinstance(text, str) and pd.isna(text)):
        return ""
    return re.sub(r"\s+", " ", text).strip().lower()


def identical_text_groups(texts) -> np.ndarray:
    codes, _ = pd.factorize(pd.Series([_group_key(t) for t in texts]), sort=True)
    return codes


def tfidf_svd_representation(texts, n_components: int, seed: int) -> np.ndarray:
    """Unsupervised (no labels); fitted on all cases, which is transductive but
    outcome-blind."""
    matrix = TfidfVectorizer(
        ngram_range=(1, 2), min_df=2, sublinear_tf=True, max_features=50000
    ).fit_transform(list(texts))
    n = min(n_components, matrix.shape[0] - 1, matrix.shape[1] - 1)
    svd = TruncatedSVD(n_components=n, random_state=seed)
    return svd.fit_transform(matrix).astype(np.float32)


def neighbour_section_lift(vectors, section_sets, group_ids, k: int) -> dict:
    """How much better than chance do a case's k nearest neighbours (cosine)
    share an offense section with it? lift = observed / chance.

    Only cases with at least one section are eligible, and a case's identical-text
    copies (same group id) are excluded from its neighbours and from its chance.
    """
    if not (len(vectors) == len(section_sets) == len(group_ids)):
        raise ValueError(
            "vectors, section_sets and group_ids must have the same length; got "
            f"{len(vectors)}, {len(section_sets)} and {len(group_ids)}"
        )
    keep = [i for i, s in enumerate(section_sets) if s]
    n = len(keep)
    if n < k + 2:
        raise ValueError(f"only {n} eligible cases with sections; need at least {k + 2}")
    x = np.asarray(vectors, dtype=np.float64)[keep]
    if not np.isfinite(x).all():
        raise ValueError("vectors contain non-finite values (NaN or inf) in eligible rows")
    x = x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
    sets = [section_sets[i] for i in keep]
    groups = np.asarray(group_ids)[keep]

    overlap = np.zeros((n, n), dtype=bool)
    by_key = {}
    for idx, keys in enumerate(sets):
        for key in keys:
            by_key.setdefault(key, []).append(idx)
    for members in by_key.values():
        m = np.asarray(members)
        overlap[np.ix_(m, m)] = True

    valid = groups[:, None] != groups[None, :]  # also excludes self
    similarity = np.where(valid, x @ x.T, -np.inf)
    top = np.argpartition(-similarity, k, axis=1)[:, :k]
    rows = np.arange(n)[:, None]
    chosen_valid = valid[rows, top]
    hits = (overlap[rows, top] & chosen_valid).sum(axis=1)
    counts = chosen_valid.sum(axis=1)
    usable = (counts > 0) & (valid.sum(axis=1) > 0)
    if not usable.any():  # e.g. every eligible case is in one identical-text group
        return {"eligible": int(n), "observed": math.nan, "chance": math.nan, "lift": math.nan}

    observed = float((hits[usable] / counts[usable]).mean())
    chance = float(((overlap & valid).sum(axis=1)[usable] / valid.sum(axis=1)[usable]).mean())
    lift = observed / chance if chance > 0 else math.nan
    return {"eligible": int(n), "observed": observed, "chance": chance, "lift": float(lift)}


def select_representation(lifts: dict, cfg: RepresentationConfig) -> dict:
    """Pre-registered rule. Only representations whose lift is finite and at least
    `min_section_lift` qualify; if both qualify, prefer the base embeddings unless
    TF-IDF is better by more than `prefer_base_margin`."""
    passing = {
        name: lift
        for name, lift in lifts.items()
        if math.isfinite(lift) and lift >= cfg.min_section_lift - _TOLERANCE
    }
    if not passing:
        return {
            "selected": None,
            "reason": f"no representation reached the minimum section lift of {cfg.min_section_lift}",
        }
    if len(passing) == 1:
        name = next(iter(passing))
        return {"selected": name, "reason": f"only {name} reached the minimum section lift"}
    if passing["base"] >= passing["tfidf_svd"] - cfg.prefer_base_margin - _TOLERANCE:
        return {"selected": "base", "reason": "both qualified; base is within the preference margin"}
    return {"selected": "tfidf_svd", "reason": "both qualified; tfidf_svd is better by more than the margin"}
