import dataclasses
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from .baselines import tfidf_baseline_predict
from .embed import extract_embeddings
from .environment import collect_environment
from .gate import evaluate_gate
from .metrics import constant_accuracy, majority_accuracy, summarize, train_majority_class
from .prepare import build_model_frame
from .splits import make_splits
from .train import predict_logits, train_classifier

logger = logging.getLogger(__name__)

STALE_OUTPUTS = (
    "embeddings_base.npy", "embeddings_finetuned.npy", "embedding_index.csv",
    "metrics.json", "splits.csv",
)


def run_phase2(unified, cfg, tokenizer, make_classifier, make_encoder, device, out_dir, *, mode: str, smoke: bool = False) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name in STALE_OUTPUTS:
        (out / name).unlink(missing_ok=True)

    frame = build_model_frame(unified, mode=mode)
    target_policy = frame.attrs["target_policy"]
    splits = make_splits(frame, cfg.val_fraction, cfg.test_fraction, cfg.split_seed)
    train, val, test = splits["train"], splits["val"], splits["test"]
    split_table = pd.concat(splits.values())[["case_id", "split"]]
    split_table.to_csv(out / "splits.csv", index=False)
    split_sizes = {
        name: {"n": len(df), "by_source": df["source_dataset"].value_counts().to_dict()}
        for name, df in splits.items()
    }
    logger.info("split sizes: %s", split_sizes)

    y_test = test["label"].to_numpy()
    sources = test["source_dataset"].to_numpy()
    majority_class = train_majority_class(train["label"])
    majority = constant_accuracy(y_test, majority_class)
    tfidf_pred = tfidf_baseline_predict(
        train["text"], train["label"], test["text"], seed=cfg.split_seed
    )
    baselines = {
        "majority_class_from_train": majority_class,
        "majority_accuracy": majority,
        "majority_accuracy_definition": "constant class chosen from the training labels, scored as a fixed predictor on the test labels",
        "majority_accuracy_historical_definition_for_comparison": majority_accuracy(y_test),
        "tfidf": summarize(y_test, tfidf_pred, sources, cfg.bootstrap_samples, cfg.split_seed, majority_class=majority_class),
    }

    runs = []
    best = {"val": -1.0, "model": None, "seed": None}
    model_revision = None
    for seed in cfg.seeds:
        torch.manual_seed(seed)
        classifier = make_classifier()
        if model_revision is None:
            model_revision = getattr(classifier.config, "_commit_hash", None)
        model, info = train_classifier(
            classifier, tokenizer, train["text"], train["label"],
            val["text"], val["label"], cfg, device, seed,
        )
        pred = predict_logits(
            model, tokenizer, test["text"], cfg.max_length, cfg.batch_size, device
        ).argmax(axis=1)
        runs.append(
            {"seed": seed, **info,
             "test": summarize(y_test, pred, sources, cfg.bootstrap_samples, seed, majority_class=majority_class)}
        )
        classifier = None
        if info["best_val_macro_f1"] > best["val"]:
            best = {"val": info["best_val_macro_f1"], "model": model.to("cpu"), "seed": seed}
        model = None
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    f1s = [r["test"]["pooled"]["macro_f1"] for r in runs]
    best_seed_f1 = next(f for r, f in zip(runs, f1s) if r["seed"] == best["seed"])
    accs = [r["test"]["pooled"]["accuracy"] for r in runs]
    gate = evaluate_gate(
        float(np.mean(f1s)), float(np.mean(accs)), majority,
        baselines["tfidf"]["pooled"]["macro_f1"], cfg,
    )
    result = {
        "target_policy": target_policy,
        "smoke": smoke,
        "config": dataclasses.asdict(cfg),
        "split_sizes": split_sizes,
        "baselines": baselines,
        "runs": runs,
        "summary": {
            "macro_f1_mean": float(np.mean(f1s)),
            "macro_f1_sd": float(np.std(f1s, ddof=1)) if len(f1s) > 1 else 0.0,
            "best_seed_test_macro_f1": best_seed_f1,
            "accuracy_mean": float(np.mean(accs)),
            "best_seed_by_val": best["seed"],
        },
        "gate": {"passed": gate.passed, "reasons": gate.reasons},
        "environment": collect_environment(unified, cfg.model_revision or model_revision),
        "embeddings_written": False,
    }
    (out / "metrics.json").write_text(json.dumps(result, indent=2, default=float), encoding="utf-8")

    if not gate.passed:
        logger.warning("Gate FAILED, no embeddings written: %s", gate.reasons)
        return result

    split_by_case = split_table.set_index("case_id")["split"]
    pd.DataFrame(
        {
            "case_id": frame["case_id"],
            "split": frame["case_id"].map(split_by_case),
            "source_dataset": frame["source_dataset"],
            "smoke": bool(smoke),
        }
    ).to_csv(out / "embedding_index.csv", index=False)
    np.save(out / "embeddings_base.npy", extract_embeddings(
        make_encoder(), tokenizer, frame["text"], cfg.max_length, cfg.batch_size, device))
    np.save(out / "embeddings_finetuned.npy", extract_embeddings(
        best["model"].base_model, tokenizer, frame["text"], cfg.max_length, cfg.batch_size, device))
    result["embeddings_written"] = True
    (out / "metrics.json").write_text(json.dumps(result, indent=2, default=float), encoding="utf-8")
    logger.info("Gate passed; embeddings written to %s", out)
    return result
