import hashlib
import sys

import numpy as np
import pandas as pd
import sklearn
import torch
import transformers


def collect_environment(unified, model_revision) -> dict:
    return {
        "python": sys.version,
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "scikit_learn": sklearn.__version__,
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "cuda_device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "model_revision": model_revision,
        "data_sha256": hashlib.sha256(unified.to_csv(index=False, lineterminator="\n").encode("utf-8")).hexdigest(),
    }
