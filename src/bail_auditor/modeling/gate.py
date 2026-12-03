import math
from dataclasses import dataclass, field

from .config import Phase2Config


_TOLERANCE = 1e-9


@dataclass(frozen=True)
class GateResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)


def evaluate_gate(
    macro_f1: float,
    accuracy: float,
    majority_accuracy: float,
    tfidf_macro_f1: float,
    cfg: Phase2Config,
) -> GateResult:
    """TRD §6 hard gate: clustering must not run on embeddings from a weak model."""
    reasons: list[str] = []
    inputs = {
        "macro-F1": macro_f1,
        "accuracy": accuracy,
        "majority accuracy": majority_accuracy,
        "TF-IDF macro-F1": tfidf_macro_f1,
    }
    non_finite = False
    for label, value in inputs.items():
        if not math.isfinite(value):
            non_finite = True
            reasons.append(f"{label} is not a finite number ({value})")
    if non_finite:
        return GateResult(passed=False, reasons=reasons)

    if macro_f1 < cfg.min_macro_f1 - _TOLERANCE:
        reasons.append(f"macro-F1 {macro_f1:.3f} is below the required {cfg.min_macro_f1:.3f}")
    if accuracy < majority_accuracy + cfg.min_margin_over_majority - _TOLERANCE:
        reasons.append(
            f"accuracy {accuracy:.3f} is not at least {cfg.min_margin_over_majority:.2f} "
            f"above the majority-class accuracy {majority_accuracy:.3f}"
        )
    if macro_f1 < tfidf_macro_f1 - cfg.max_shortfall_vs_tfidf - _TOLERANCE:
        reasons.append(
            f"macro-F1 {macro_f1:.3f} is more than {cfg.max_shortfall_vs_tfidf:.2f} "
            f"below the TF-IDF baseline {tfidf_macro_f1:.3f}"
        )
    return GateResult(passed=not reasons, reasons=reasons)
