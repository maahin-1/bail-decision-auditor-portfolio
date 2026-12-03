"""Proper scoring rules, calibration error and a paired bootstrap (design spec section 4)."""
import numpy as np

_EPS = 1e-12


def _arrays(y, p):
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    if y.shape != p.shape or y.ndim != 1 or len(y) == 0:
        raise ValueError("y and p must be equal-length, non-empty 1-D arrays")
    if not np.isfinite(p).all() or (p < 0).any() or (p > 1).any():
        raise ValueError("probabilities must be finite and within [0, 1]")
    return y, p


def brier(y, p) -> float:
    y, p = _arrays(y, p)
    return float(np.mean((p - y) ** 2))


def log_loss(y, p) -> float:
    y, p = _arrays(y, p)
    p = np.clip(p, _EPS, 1 - _EPS)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def reliability(y, p, bins: int = 10) -> list:
    """Equal-width bins on predicted probability: count, mean confidence, observed rate (empty bins skipped)."""
    y, p = _arrays(y, p)
    index = np.minimum((p * bins).astype(int), bins - 1)
    rows = []
    for b in range(bins):
        mask = index == b
        if mask.any():
            rows.append({"bin": b, "n": int(mask.sum()), "mean_confidence": float(p[mask].mean()),
                         "observed_rate": float(y[mask].mean())})
    return rows


def ece(y, p, bins: int = 10) -> float:
    y, p = _arrays(y, p)
    return float(sum(r["n"] * abs(r["mean_confidence"] - r["observed_rate"]) for r in reliability(y, p, bins))
                 / len(y))


def macro_f1_at(y, p, threshold: float = 0.5) -> float:
    y, p = _arrays(y, p)
    pred = (p >= threshold).astype(int)
    scores = []
    for cls in (0, 1):
        tp = float(((pred == cls) & (y == cls)).sum())
        fp = float(((pred == cls) & (y != cls)).sum())
        fn = float(((pred != cls) & (y == cls)).sum())
        scores.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return float(np.mean(scores))


def accuracy_at(y, p, threshold: float = 0.5) -> float:
    y, p = _arrays(y, p)
    return float(np.mean((p >= threshold).astype(int) == y))


def paired_brier_difference(y, p_base, p_arm, n_boot: int, seed: int, alpha: float = 0.05) -> dict:
    """Brier(base) - Brier(arm) with a paired bootstrap interval; positive = the arm is better."""
    y, p_base = _arrays(y, p_base)
    _, p_arm = _arrays(y, p_arm)
    se_base, se_arm = (p_base - y) ** 2, (p_arm - y) ** 2
    rng = np.random.default_rng(seed)
    n = len(y)
    draws = np.empty(n_boot)
    for i in range(n_boot):
        pick = rng.integers(0, n, n)
        draws[i] = se_base[pick].mean() - se_arm[pick].mean()
    low, high = np.quantile(draws, [alpha / 2, 1 - alpha / 2])
    return {"difference": float(se_base.mean() - se_arm.mean()), "ci_low": float(low), "ci_high": float(high)}


def summarize(y, p, bins: int = 10) -> dict:
    return {"n": int(len(np.asarray(y))), "brier": brier(y, p), "log_loss": log_loss(y, p), "ece": ece(y, p, bins),
            "macro_f1": macro_f1_at(y, p), "accuracy": accuracy_at(y, p), "reliability": reliability(y, p, bins)}
