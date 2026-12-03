import logging

import numpy as np
import torch
from transformers import get_linear_schedule_with_warmup

from .batching import iter_batches
from .metrics import macro_f1

logger = logging.getLogger(__name__)


def predict_logits(model, tokenizer, texts, max_length, batch_size, device) -> np.ndarray:
    model.eval()
    texts = list(texts)
    outputs = []
    with torch.no_grad():
        for idx in iter_batches(len(texts), batch_size, np.arange(len(texts))):
            enc = tokenizer(
                [texts[i] for i in idx], truncation=True, max_length=max_length,
                padding=True, return_tensors="pt",
            ).to(device)
            outputs.append(model(**enc).logits.float().cpu().numpy())
    return np.concatenate(outputs) if outputs else np.zeros((0, 2), dtype=np.float32)


def train_classifier(
    model, tokenizer, train_texts, train_labels, val_texts, val_labels, cfg, device, seed
):
    """Plain-torch fine-tuning with class-weighted loss and early stopping on
    validation macro-F1. Returns the model with its best weights restored."""
    if cfg.max_epochs < 1:
        raise ValueError("max_epochs must be >= 1")

    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    model.to(device)

    texts = list(train_texts)
    labels = np.asarray(train_labels)
    counts = np.bincount(labels, minlength=2).astype(float)
    weights = torch.tensor(
        len(labels) / (2.0 * np.maximum(counts, 1.0)), dtype=torch.float32, device=device
    )
    loss_fn = torch.nn.CrossEntropyLoss(weight=weights)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=cfg.learning_rate, weight_decay=cfg.weight_decay
    )
    steps_per_epoch = max(1, -(-len(texts) // cfg.batch_size))
    total_steps = steps_per_epoch * cfg.max_epochs
    scheduler = get_linear_schedule_with_warmup(
        optimizer, int(cfg.warmup_fraction * total_steps), total_steps
    )

    best = {"macro_f1": -1.0, "epoch": 0, "state": None}
    history = []
    stale = 0
    for epoch in range(1, cfg.max_epochs + 1):
        model.train()
        epoch_loss = 0.0
        for idx in iter_batches(len(texts), cfg.batch_size, rng.permutation(len(texts))):
            enc = tokenizer(
                [texts[i] for i in idx], truncation=True, max_length=cfg.max_length,
                padding=True, return_tensors="pt",
            ).to(device)
            batch_labels = torch.tensor(labels[idx], dtype=torch.long, device=device)
            loss = loss_fn(model(**enc).logits, batch_labels)
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            scheduler.step()
            epoch_loss += float(loss.detach()) * len(idx)

        val_pred = predict_logits(
            model, tokenizer, val_texts, cfg.max_length, cfg.batch_size, device
        ).argmax(axis=1)
        val_f1 = macro_f1(val_labels, val_pred)
        history.append(
            {"epoch": epoch, "train_loss": epoch_loss / len(texts), "val_macro_f1": val_f1}
        )
        logger.info("seed %d epoch %d: loss %.4f val macro-F1 %.3f",
                    seed, epoch, epoch_loss / len(texts), val_f1)

        if val_f1 > best["macro_f1"]:
            best = {
                "macro_f1": val_f1,
                "epoch": epoch,
                "state": {k: v.detach().cpu().clone() for k, v in model.state_dict().items()},
            }
            stale = 0
        else:
            stale += 1
            if stale >= cfg.patience:
                break

    if best["state"] is None:
        raise RuntimeError("training produced no epoch with a finite validation macro-F1")

    model.load_state_dict(best["state"])
    return model, {
        "best_epoch": best["epoch"],
        "best_val_macro_f1": best["macro_f1"],
        "history": history,
    }
