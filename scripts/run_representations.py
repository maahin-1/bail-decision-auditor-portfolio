import argparse
import dataclasses
import json
import logging
import sys
from pathlib import Path

import pandas as pd
import torch
from transformers import AutoModel, AutoTokenizer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bail_auditor.modeling.representation_pipeline import run_representations  # noqa: E402
from bail_auditor.modeling.representations import RepresentationConfig  # noqa: E402
from run_phase2 import resolve_model_revision  # noqa: E402

DEFAULT_OUT = "artifacts/phase2b"


def resolve_out_dir(out) -> str:
    return out or DEFAULT_OUT


def main() -> int:
    parser = argparse.ArgumentParser(description="Phase 2b: outcome-blind representations + quality check.")
    parser.add_argument("--csv", default="data/processed/unified_cases.csv")
    parser.add_argument("--out", default=None)
    parser.add_argument("--revision", default=None, help="pin a model commit sha (default: current Hub head)")
    parser.add_argument("--batch-size", type=int, default=None)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    cfg = RepresentationConfig()
    if args.batch_size is not None:
        cfg = dataclasses.replace(cfg, batch_size=args.batch_size)
    cfg = dataclasses.replace(cfg, model_revision=resolve_model_revision(cfg.model_name, args.revision))
    logging.getLogger(__name__).info("model %s revision: %s", cfg.model_name, cfg.model_revision)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(cfg.model_name, revision=cfg.model_revision)
    report = run_representations(
        pd.read_csv(args.csv), cfg, tokenizer,
        # use_safetensors=False loads pytorch_model.bin from the PINNED commit; the default
        # would pull an auto-converted safetensors file from a moving pull-request ref.
        lambda: AutoModel.from_pretrained(cfg.model_name, revision=cfg.model_revision, use_safetensors=False),
        device, resolve_out_dir(args.out),
    )
    print(json.dumps({"lifts": report["lifts"], "selection": report["selection"]}, indent=2))
    return 0 if report["selection"]["selected"] else 2


if __name__ == "__main__":
    sys.exit(main())
