import numpy as np


def iter_batches(n: int, batch_size: int, order: np.ndarray):
    """Yield index arrays covering `order` in chunks of `batch_size`."""
    for start in range(0, n, batch_size):
        yield order[start : start + batch_size]
