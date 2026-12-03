import numpy as np
import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

from bail_auditor.modeling.embed import extract_embeddings  # noqa: E402

TEXTS = ["accused custody release", "flight risk strong evidence court theft"]


def test_embeddings_have_one_row_per_text_and_are_deterministic(
    make_tiny_encoder, tiny_tokenizer
):
    encoder = make_tiny_encoder()
    a = extract_embeddings(encoder, tiny_tokenizer, TEXTS, 16, 2, "cpu")
    b = extract_embeddings(encoder, tiny_tokenizer, TEXTS, 16, 2, "cpu")
    assert a.shape == (2, 32)
    assert a.dtype == np.float32
    np.testing.assert_allclose(a, b)


def test_padding_does_not_change_an_embedding(make_tiny_encoder, tiny_tokenizer):
    encoder = make_tiny_encoder()
    alone = extract_embeddings(encoder, tiny_tokenizer, [TEXTS[0]], 16, 1, "cpu")
    batched = extract_embeddings(encoder, tiny_tokenizer, TEXTS, 16, 2, "cpu")
    np.testing.assert_allclose(alone[0], batched[0], atol=1e-4)


def test_empty_input_returns_zero_rows(make_tiny_encoder, tiny_tokenizer):
    out = extract_embeddings(make_tiny_encoder(), tiny_tokenizer, [], 16, 2, "cpu")
    assert out.shape == (0, 32)
