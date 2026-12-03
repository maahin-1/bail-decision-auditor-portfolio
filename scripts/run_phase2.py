import argparse
import dataclasses
import json
import logging
import sys
from pathlib import Path

import pandas as pd
import torch
from transformers import AutoModel, AutoModelForSequenceClassification, AutoTokenizer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.modeling.config import Phase2Config  # noqa: E402
from bail_auditor.modeling.pipeline import run_phase2  # noqa: E402


def resolve_out_dir(out, smoke: bool) -> str:
    if out:
        return out
    return "artifacts/phase2_smoke" if smoke else "artifacts/phase2"


def _hub_sha(model_name: str) -> str:
    from huggingface_hub import HfApi

    return HfApi().model_info(model_name).sha


def resolve_model_revision(model_name, pinned=None, lookup=None) -> str:
    if pinned:
        return pinned
    return (lookup or _hub_sha)(model_name)


def _holds_real_run(out_dir) -> bool:
    try:
        existing = json.loads((Path(out_dir) / "metrics.json").read_text(encoding="utf-8"))
        if isinstance(existing, dict) and existing.get("smoke") is False:
            return True
    except (OSError, ValueError):
        pass
    try:
        index = pd.read_csv(Path(out_dir) / "embedding_index.csv")
        if "smoke" in index.columns and len(index) > 0:
            return bool((index["smoke"].astype(str).str.lower() == "false").all())
    except Exception:
        pass
    return False


def check_smoke_overwrite(out_dir, smoke: bool) -> None:
    if not smoke:
        return
    if _holds_real_run(out_dir):
        raise SystemExit(
            f"Refusing to run --smoke into {out_dir}: it holds a real (non-smoke) run. "
            "Choose a different --out."
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Phase 2: fine-tune, evaluate, gate, embed.")
    parser.add_argument("--mode", choices=("validated", "historical"), default="validated",
                        help="validated (default): needs the target-status table and leaves quarantined ILDC bail targets out. "
                             "historical: reproduce an earlier run on the original table; never valid evidence")
    parser.add_argument("--csv", default=None,
                        help="default: data/processed/unified_cases.targets_v2.csv (validated) or unified_cases.csv (historical)")
    parser.add_argument("--out", default=None,
                        help="output dir (default artifacts/phase2, or artifacts/phase2_smoke with --smoke)")
    parser.add_argument("--smoke", action="store_true",
                        help="150 cases per source, 1 seed, 1 epoch, gate disabled: a fast GPU/pipeline check")
    parser.add_argument("--batch-size", type=int, default=None,
                        help="override the config batch size (e.g. lower it if a T4 runs out of memory)")
    parser.add_argument("--revision", default=None,
                        help="pin a model commit sha (default: resolve the current Hub head)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    out_dir = resolve_out_dir(args.out, args.smoke)
    check_smoke_overwrite(out_dir, args.smoke)

    cfg = Phase2Config()
    df = pd.read_csv(args.csv or ("data/processed/unified_cases.targets_v2.csv" if args.mode == "validated" else "data/processed/unified_cases.csv"))
    if args.smoke:
        df = df.sample(frac=1, random_state=0).groupby("source_dataset").head(150)
        cfg = dataclasses.replace(
            cfg, seeds=(13,), max_epochs=1, bootstrap_samples=50,
            min_macro_f1=0.0, min_margin_over_majority=-1.0, max_shortfall_vs_tfidf=1.0,
        )
    if args.batch_size is not None:
        cfg = dataclasses.replace(cfg, batch_size=args.batch_size)

    revision = resolve_model_revision(cfg.model_name, args.revision)
    cfg = dataclasses.replace(cfg, model_revision=revision)
    logging.getLogger(__name__).info("model %s revision: %s", cfg.model_name, revision)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    logging.getLogger(__name__).info("device: %s", device)
    tokenizer = AutoTokenizer.from_pretrained(cfg.model_name, revision=cfg.model_revision)
    result = run_phase2(
        df, cfg, tokenizer,
        lambda: AutoModelForSequenceClassification.from_pretrained(
            cfg.model_name, num_labels=2, revision=cfg.model_revision),
        lambda: AutoModel.from_pretrained(cfg.model_name, revision=cfg.model_revision),
        device, out_dir, mode=args.mode, smoke=args.smoke,
    )
    print(json.dumps({"smoke": result["smoke"], "summary": result["summary"], "gate": result["gate"]}, indent=2))
    return 0 if result["gate"]["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
