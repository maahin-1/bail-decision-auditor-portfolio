"""How much do the orders without a recorded outcome change a court's grant rate?

A court-level estimate from a random sample of those orders that a reader labelled granted, denied or unclear
(unclear = no decision: withdrawn, infructuous, default and similar). Crude rates only: the offense type of the
unrecorded orders is not read. Counts and rates in, counts and rates out; no case data.
"""
import numpy as np


def corrected_rate(granted: int, denied: int, unrecorded: int, sample: dict, *, n_draws: int = 5000, seed: int = 7) -> dict:
    """granted, denied: orders with a recorded outcome. unrecorded: orders without one. sample: reader counts for a
    random sample of the unrecorded orders, keys granted, denied, unclear."""
    counts = np.array([sample["granted"], sample["denied"], sample["unclear"]], dtype=float)
    n = int(counts.sum())
    labelled_only = granted / (granted + denied)
    if unrecorded == 0:
        return {"labelled_only_rate": labelled_only, "corrected_rate": labelled_only, "ci_low": labelled_only,
                "ci_high": labelled_only, "decided_share_of_unrecorded": 0.0, "n_sample": n}
    if n == 0:
        raise ValueError("an empty sample cannot describe the unrecorded orders")
    shares = counts / n

    def rate(g_share, d_share):
        got, lost = granted + unrecorded * g_share, denied + unrecorded * d_share
        return got / (got + lost)

    rng = np.random.default_rng(seed)
    draws = rng.dirichlet(counts + 1.0, size=n_draws)            # add-one smoothing keeps empty cells possible
    boot = rate(draws[:, 0], draws[:, 1])
    low, high = np.percentile(boot, [2.5, 97.5])
    return {"labelled_only_rate": float(labelled_only), "corrected_rate": float(rate(shares[0], shares[1])),
            "ci_low": float(low), "ci_high": float(high), "decided_share_of_unrecorded": float(shares[0] + shares[1]),
            "n_sample": n}
