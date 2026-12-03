import numpy as np
import torch

from .batching import iter_batches


def extract_embeddings(encoder, tokenizer, texts, max_length, batch_size, device) -> np.ndarray:
    """Masked mean-pooled last hidden state (TRD §4.3). Padding tokens are
    excluded from the mean, so a text embeds identically alone or in a batch."""
    encoder.eval()
    encoder.to(device)
    texts = list(texts)
    chunks = []
    with torch.no_grad():
        for idx in iter_batches(len(texts), batch_size, np.arange(len(texts))):
            enc = tokenizer(
                [texts[i] for i in idx], truncation=True, max_length=max_length,
                padding=True, return_tensors="pt",
            ).to(device)
            hidden = encoder(**enc).last_hidden_state
            mask = enc["attention_mask"].unsqueeze(-1).to(hidden.dtype)
            pooled = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1.0)
            chunks.append(pooled.float().cpu().numpy())
    if not chunks:
        return np.zeros((0, encoder.config.hidden_size), dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32)
