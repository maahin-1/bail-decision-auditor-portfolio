import dataclasses
import hashlib
import json
import math
import logging
import os
from pathlib import Path

import numpy as np
import pandas as pd

from .embed import extract_embeddings
from .environment import collect_environment
from .representations import (
    RepresentationConfig,
    identical_text_groups,
    neighbour_section_lift,
    representation_text,
    select_representation,
    tfidf_svd_representation,
)
from .sections import section_keys

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = ["case_id", "source_dataset", "fact_summary", "offense_sections"]
STALE_OUTPUTS = (
    "representations_base.npy",
    "representations_tfidf_svd.npy",
    "representation_index.csv",
    "representation_report.json",
    "representation_report.json.tmp",
)


def _finite_or_none(value):
    """Recursively replace non-finite floats with None so the report is strict JSON."""
    if isinstance(value, dict):
        return {k: _finite_or_none(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite_or_none(v) for v in value]
    if isinstance(value, (float, np.floating)) and not math.isfinite(value):
        return None
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_report_atomically(path: Path, report: dict) -> None:
    """Temp file in the same directory, then os.replace: a crash never leaves a truncated report."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(_finite_or_none(report), indent=2, default=float, allow_nan=False), encoding="utf-8")
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def run_representations(unified, cfg, tokenizer, make_encoder, device, out_dir) -> dict:
    """Outcome-blind representations + the pre-registered quality check.

    Never reads an `outcome` column. The report is written LAST, so a crash can
    never leave a report next to missing or stale vectors.
    """
    missing = [c for c in REQUIRED_COLUMNS if c not in unified.columns]
    if missing:
        raise ValueError(f"unified frame missing required columns: {missing}")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name in STALE_OUTPUTS:
        (out / name).unlink(missing_ok=True)

    texts = unified["fact_summary"].map(representation_text)
    groups = identical_text_groups(texts)
    section_sets = [section_keys(s) for s in unified["offense_sections"]]

    tfidf = tfidf_svd_representation(texts, cfg.svd_components, cfg.svd_seed)
    encoder = make_encoder()
    model_revision = cfg.model_revision or getattr(
        getattr(encoder, "config", None), "_commit_hash", None
    )
    base = extract_embeddings(encoder, tokenizer, texts, cfg.max_length, cfg.batch_size, device)

    lifts = {
        "base": neighbour_section_lift(base, section_sets, groups, cfg.k_neighbours),
        "tfidf_svd": neighbour_section_lift(tfidf, section_sets, groups, cfg.k_neighbours),
    }
    selection = select_representation({n: v["lift"] for n, v in lifts.items()}, cfg)
    logger.info("section lift: %s | selection: %s", {n: v["lift"] for n, v in lifts.items()}, selection)

    np.save(out / "representations_base.npy", base)
    np.save(out / "representations_tfidf_svd.npy", tfidf)
    pd.DataFrame(
        {
            "case_id": unified["case_id"].to_numpy(),
            "source_dataset": unified["source_dataset"].to_numpy(),
            "eligible_for_check": [bool(s) for s in section_sets],
        }
    ).to_csv(out / "representation_index.csv", index=False)

    eligible = np.array([bool(s) for s in section_sets], dtype=bool)
    sources = unified["source_dataset"].to_numpy()
    eligible_by_source = {
        str(src): {"n": int((sources == src).sum()), "eligible": int(eligible[sources == src].sum())}
        for src in pd.unique(sources)
    }
    artifact_names = ("representations_base.npy", "representations_tfidf_svd.npy", "representation_index.csv")

    report = {
        "config": dataclasses.asdict(cfg),
        "environment": collect_environment(unified, model_revision),
        "n_cases": int(len(unified)),
        "shapes": {"base": list(base.shape), "tfidf_svd": list(tfidf.shape)},
        "eligible_by_source": eligible_by_source,
        "artifacts_sha256": {name: _sha256(out / name) for name in artifact_names},
        "lifts": lifts,
        "selection": selection,
    }
    _write_report_atomically(out / "representation_report.json", report)
    return report
