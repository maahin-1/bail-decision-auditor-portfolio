"""Run the arms, score them against baseline A and write one aggregate-only report (design spec 4 and 5)."""
import dataclasses
import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..audit.report import check_guardrails, finite_or_none, write_report_atomically
from .baseline import PRIMARY, baseline_arms, recalibrate_on_validation
from .data import split_frames
from .metrics import paired_brier_difference, summarize


@dataclass(frozen=True)
class DecisionConfig:
    """Frozen before any model arm was run (design spec 2026-10-17). Do not change after seeing results."""

    min_brier_improvement: float = 0.01
    min_macro_f1: float = 0.695            # 0.715 TF-IDF reference from Phase 2 minus the 0.02 allowed shortfall
    n_boot: int = 2000
    seed: int = 7
    alpha: float = 0.05
    bins: int = 10


def verdict(diff: dict, macro_f1: float, cfg: DecisionConfig) -> str:
    guard = macro_f1 >= cfg.min_macro_f1
    if diff["difference"] >= cfg.min_brier_improvement and diff["ci_low"] > 0 and guard:
        return "passes"
    if diff["difference"] >= cfg.min_brier_improvement:
        return "inconclusive"
    return "no improvement"


CAVEATS = (
    "Internal benchmark only; nothing here predicts any individual case and no per-case output is stored.",
    "Test split of 200 cases: only large improvements can be shown; an inconclusive result is a result.",
    "Accuracy and speed figures published for these models are self-reported or from blogs and were not verified.",
    "Laya's own documentation states its released checkpoints are over-confident; Kev calibrates with a single "
    "fitted temperature. Both are therefore also reported after Platt scaling on the validation split.",
    "Texts are masked only for outcome-revealing phrases; party names can remain in some fact summaries.",
)


def run_experiment(frame, model_arms, cfg, out_dir=None, environment=None,
                   file_name="decision_experiment.json") -> dict:
    """`model_arms`: {name: callable(train, val, test) -> (p_val, p_test)} giving P(granted) for the validation and
    test cases. Per-case probabilities live only in memory; the report holds aggregates."""
    train, val, test = split_frames(frame)
    y_val, y_test = val["label"].to_numpy(), test["label"].to_numpy()
    base = baseline_arms(train, val, test, cfg.seed)
    results = {name: {"raw": summarize(y_test, p, cfg.bins)} for name, p in base.items()}
    probabilities = {name: p for name, p in base.items()}
    for name, run in model_arms.items():
        p_val, p_test = run(train, val, test)
        p_val, p_test = np.asarray(p_val, dtype=float), np.asarray(p_test, dtype=float)
        if len(p_val) != len(val) or len(p_test) != len(test):
            raise ValueError(f"arm {name} returned the wrong number of probabilities")
        probabilities[f"{name}"] = p_test
        probabilities[f"{name}__platt"] = recalibrate_on_validation(p_val, y_val, p_test)
        results[name] = {"raw": summarize(y_test, p_test, cfg.bins),
                         "val_platt": summarize(y_test, probabilities[f"{name}__platt"], cfg.bins)}

    reference = probabilities[PRIMARY]
    for name, forms in results.items():
        for form, metrics in forms.items():
            key = name if form == "raw" else f"{name}__platt"
            if name == PRIMARY:
                continue
            metrics["vs_baseline"] = paired_brier_difference(y_test, reference, probabilities[key], cfg.n_boot,
                                                             cfg.seed, cfg.alpha)
            metrics["verdict"] = verdict(metrics["vs_baseline"], metrics["macro_f1"], cfg)
    bar = {name: forms["val_platt"]["verdict"] for name, forms in results.items() if "val_platt" in forms}

    smoke = bool((environment or {}).get("smoke"))
    report = {
        "label": ("SMOKE RUN, NOT A RESULT (tiny subset, plumbing check only). " if smoke else "")
                 + "Decision-model calibration experiment, internal benchmark (design spec 2026-10-17).",
        "config": dataclasses.asdict(cfg),
        "split_sizes": {"train": len(train), "val": len(val), "test": len(test)},
        "data_sha256": hashlib.sha256(frame.to_csv(index=False, lineterminator="\n").encode("utf-8")).hexdigest(),
        "baseline_arm": PRIMARY,
        "arms": results,
        "bar_verdicts": bar,
        "environment": environment or {},
        "caveats": list(CAVEATS),
    }
    report = finite_or_none(report)
    check_guardrails(report)
    if out_dir is not None:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        write_report_atomically(out / file_name, report)
    return report
