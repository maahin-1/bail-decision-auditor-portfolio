"""Local classifier ladder on the v2 orders (plan section "Classifier on v2"). Post-hoc, labels unvalidated.

A court-only rate, B structured logistic regression, C TF-IDF on the masked HEAD plus the structured
features of B, T a TF-IDF on the raw TAIL as a leakage control. Same grouped split for all, paired bootstrap
for C minus B. No per-case prediction leaves this module; only aggregate metrics and the top terms.
"""
import numpy as np
import pandas as pd
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import OneHotEncoder

from bail_auditor.decision.metrics import brier, ece, macro_f1_at
from bail_auditor.modeling.splits import make_splits

STRUCTURED = ["court", "bail_type", "crime_category", "year"]
C_GRID = (0.1, 1.0, 10.0)
MIN_F1_GAIN = 0.02


def split_frame(df: pd.DataFrame, seed: int = 7, val: float = 0.15, test: float = 0.15) -> pd.Series:
    """Phase 2 grouped split on identical HEAD text, stratified by court x label. One split name per row."""
    text_key = df["head"].str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
    frame = pd.DataFrame({
        "group_id": pd.factorize(text_key, sort=True)[0],
        "stratum": df["court"].astype(str) + "|" + df["label"].astype(str),
        "pos": np.arange(len(df)),
    })
    splits = make_splits(frame, val, test, seed)
    names = np.empty(len(df), dtype=object)
    for name, part in splits.items():
        names[part["pos"].to_numpy()] = name
    return pd.Series(names, index=df.index, name="split")


def _fit_predict(x_train, y_train, x_val, y_val, x_test):
    """Pick C by validation Brier from a fixed grid, then predict the test split."""
    best = None
    for c in C_GRID:
        model = LogisticRegression(C=c, max_iter=2000).fit(x_train, y_train)
        score = brier(y_val, model.predict_proba(x_val)[:, 1])
        if best is None or score < best[0]:
            best = (score, model)
    return best[1].predict_proba(x_test)[:, 1], best[1]


def _metrics(y, p):
    return {"macro_f1": macro_f1_at(y, p), "brier": brier(y, p), "ece": ece(y, p),
            "accuracy": float(np.mean((np.asarray(p) >= 0.5) == np.asarray(y)))}


def _interval(values, point):
    return {"difference": float(point), "ci_low": float(np.percentile(values, 2.5)), "ci_high": float(np.percentile(values, 97.5))}


def _paired(y, pb, pc, n_boot, seed):
    rng = np.random.default_rng(seed)
    y, pb, pc = map(np.asarray, (y, pb, pc))
    f1, br = [], []
    for _ in range(n_boot):
        i = rng.integers(0, len(y), len(y))
        f1.append(macro_f1_at(y[i], pc[i]) - macro_f1_at(y[i], pb[i]))
        br.append(brier(y[i], pc[i]) - brier(y[i], pb[i]))
    return {"macro_f1": _interval(f1, macro_f1_at(y, pc) - macro_f1_at(y, pb)),
            "brier": _interval(br, brier(y, pc) - brier(y, pb))}


def _tfidf(train_text):
    return TfidfVectorizer(ngram_range=(1, 2), min_df=5, max_features=200_000, sublinear_tf=True).fit(train_text)


def run_ladder(df: pd.DataFrame, n_boot: int = 1000, seed: int = 7) -> dict:
    df = df.reset_index(drop=True)
    split = split_frame(df, seed)
    tr, va, te = (np.flatnonzero((split == s).to_numpy()) for s in ("train", "val", "test"))
    y = df["label"].to_numpy()
    enc = OneHotEncoder(handle_unknown="ignore").fit(df.iloc[tr][STRUCTURED].astype(str))
    s_all = enc.transform(df[STRUCTURED].astype(str)).tocsr()

    court_rate = df.iloc[tr].groupby("court")["label"].agg(["sum", "count"])
    smooth = (court_rate["sum"] + 1) / (court_rate["count"] + 2)
    p_a = df.iloc[te]["court"].map(smooth).fillna(float(y[tr].mean())).to_numpy()

    p_b, _ = _fit_predict(s_all[tr], y[tr], s_all[va], y[va], s_all[te])

    head_vec = _tfidf(df.iloc[tr]["head"])
    c_all = hstack([s_all, head_vec.transform(df["head"])]).tocsr()
    p_c, model_c = _fit_predict(c_all[tr], y[tr], c_all[va], y[va], c_all[te])

    tail_vec = _tfidf(df.iloc[tr]["tail"])
    t_all = tail_vec.transform(df["tail"]).tocsr()
    p_t, _ = _fit_predict(t_all[tr], y[tr], t_all[va], y[va], t_all[te])

    yt = y[te]
    models = {"A_court_only": _metrics(yt, p_a), "B_structured": _metrics(yt, p_b),
              "C_text_plus_structured": _metrics(yt, p_c), "T_tail_control": _metrics(yt, p_t)}
    c_minus_b = _paired(yt, p_b, p_c, n_boot, seed)
    numerical_gate = bool(c_minus_b["macro_f1"]["difference"] >= MIN_F1_GAIN and c_minus_b["macro_f1"]["ci_low"] > 0
                          and c_minus_b["brier"]["difference"] <= 0)
    weights = model_c.coef_[0][s_all.shape[1]:]
    terms = np.array(head_vec.get_feature_names_out())
    order = np.argsort(weights)
    return {
        "n": {"train": int(len(tr)), "val": int(len(va)), "test": int(len(te))},
        "test_grant_rate": float(yt.mean()), "models": models, "c_minus_b": c_minus_b,
        # The numerical threshold only. Whether the evaluation supports its interpretation is a separate, human-reviewed
        # assessment (awsdata/verdict.py); until one exists the claim is not allowed.
        "numerical_gate": numerical_gate, "data_validity_gate": None, "claim_allowed": False,
        "top_terms": {"granted": terms[order[-15:][::-1]].tolist(), "denied": terms[order[:15]].tolist()},
        "settings": {"seed": seed, "n_boot": n_boot, "c_grid": list(C_GRID), "min_f1_gain": MIN_F1_GAIN},
    }
