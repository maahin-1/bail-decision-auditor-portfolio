from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Phase2Config:
    model_name: str = "law-ai/InLegalBERT"
    max_length: int = 512
    batch_size: int = 16
    learning_rate: float = 2e-5
    weight_decay: float = 0.01
    warmup_fraction: float = 0.1
    max_epochs: int = 6
    patience: int = 2
    seeds: tuple = (13, 42, 2026)
    split_seed: int = 7
    val_fraction: float = 0.15
    test_fraction: float = 0.15
    bootstrap_samples: int = 1000
    # Gate (proposal; TRD §6 requires a "defined minimum bar" but gives no number).
    min_macro_f1: float = 0.70
    min_margin_over_majority: float = 0.08
    max_shortfall_vs_tfidf: float = 0.02
    model_revision: Optional[str] = None
