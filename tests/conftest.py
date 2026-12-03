import numpy as np
import pandas as pd
import pytest

from frames import build_audit_frame

VOCAB = [
    "[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]",
    "accused", "custody", "release", "weak", "evidence", "flight", "risk",
    "strong", "theft", "murder", "fraud", "court",
]


def _config():
    from transformers import BertConfig

    return BertConfig(
        vocab_size=len(VOCAB),
        hidden_size=32,
        num_hidden_layers=2,
        num_attention_heads=2,
        intermediate_size=64,
        max_position_embeddings=64,
        num_labels=2,
    )


@pytest.fixture
def tiny_tokenizer(tmp_path):
    pytest.importorskip("transformers")
    from transformers import BertTokenizerFast

    vocab_path = tmp_path / "vocab.txt"
    vocab_path.write_text("\n".join(VOCAB), encoding="utf-8")
    return BertTokenizerFast(vocab_file=str(vocab_path), do_lower_case=True)


@pytest.fixture
def make_tiny_classifier():
    pytest.importorskip("torch")
    pytest.importorskip("transformers")
    from transformers import BertForSequenceClassification

    return lambda: BertForSequenceClassification(_config())


@pytest.fixture
def make_tiny_encoder():
    pytest.importorskip("torch")
    pytest.importorskip("transformers")
    from transformers import BertModel

    return lambda: BertModel(_config())


@pytest.fixture
def make_separable():
    offenses = ["theft", "murder", "fraud"]

    def make(n_per_class, offset=0):
        texts, labels = [], []
        for i in range(n_per_class):
            n = offset + i
            texts.append(f"accused custody release weak evidence {offenses[n % 3]} case{n}")
            labels.append(1)
            texts.append(f"flight risk strong evidence {offenses[n % 3]} case{n}x")
            labels.append(0)
        return texts, labels

    return make


@pytest.fixture
def make_audit_frame():
    """Unified-schema Bail1200-like frame with a controllable planted regional effect."""
    return build_audit_frame
