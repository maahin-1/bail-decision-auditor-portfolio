"""Inventory of historical runs: which have recoverable artifacts, which survive only as a documented summary.

The specification (experiments/historical_runs_v1.json) names, for each run, the artifact files it should have left behind and the
documents that state its figures. This module only checks and reads. A figure enters the inventory in one of two ways: read from a
surviving artifact at a declared key path, or quoted from a surviving document where the quote is verified to be present verbatim.
A run with no surviving artifact is marked historical_summary_only. Nothing is recomputed or reconstructed.
"""
import re
from datetime import datetime, timezone
from pathlib import Path

from .artifacts import read_json, sha256_file, write_json
from .protocol import git_state

STATES = ("artifact_available", "partially_available", "historical_summary_only", "missing")


class InventoryError(ValueError):
    """The specification is malformed."""


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("*", "").replace("`", "")).strip()


def _read_path(obj, key_path: str):
    cur = obj
    for part in key_path.split("/"):
        if not isinstance(cur, dict) or part not in cur:
            return {"found": False}
        cur = cur[part]
    return {"found": True, "value": cur}


def _check_run(run: dict, root: Path) -> dict:
    artifacts = []
    for rel in run["expected_artifacts"]:
        path = root / rel
        present = path.is_file() or (path.is_dir() and any(path.iterdir()))        # an empty directory is not an artifact
        entry = {"path": rel, "present": present}
        if present and path.is_file():
            entry.update({"sha256": sha256_file(path), "bytes": path.stat().st_size})
        elif present:
            entry["is_directory"] = True
            entry["entries"] = sum(1 for _ in path.iterdir())
        artifacts.append(entry)
    values = []
    for spec in run.get("artifact_values", []):
        source = root / spec["artifact"]
        if source.is_file():
            try:
                found = _read_path(read_json(source), spec["key_path"])
            except ValueError:
                found = {"found": False, "error": "unreadable JSON"}
        else:
            found = {"found": False, "error": "artifact absent"}
        values.append({"artifact": spec["artifact"], "key_path": spec["key_path"], "meaning": spec.get("meaning"), **found})
    documented = []
    for doc in run.get("documents", []):
        path = root / doc["path"]
        verified = path.is_file() and _normalize(doc["quote"]) in _normalize(path.read_text(encoding="utf-8", errors="replace"))
        documented.append({"source": doc["path"], "quote": doc["quote"], "quote_verified_verbatim": bool(verified)})
    present_n = sum(a["present"] for a in artifacts)
    if present_n == len(artifacts) and artifacts:
        state = "artifact_available"
    elif present_n:
        state = "partially_available"
    elif any(d["quote_verified_verbatim"] for d in documented):
        state = "historical_summary_only"
    else:
        state = "missing"
    return {"run_id": run["run_id"], "title": run["title"], "date": run.get("date"), "task": run.get("task"),
            "data_population": run.get("data_population"), "evidence_state": state,
            # true only if every expected artifact is present AND at least one declared metric was actually read from an artifact
            "metrics_readable_from_artifact": bool(state == "artifact_available" and values and all(v["found"] for v in values)),
            "expected_artifacts": artifacts, "values_read_from_artifacts": values, "documented_figures": documented,
            "comparability": run.get("comparability"),
            "not_recreated": "no metric of this run was recomputed or reconstructed for this inventory"}


def build_inventory(spec_path, root) -> dict:
    root = Path(root)
    spec = read_json(spec_path)
    if "runs" not in spec or not spec["runs"]:
        raise InventoryError("the specification lists no runs")
    ids = [r["run_id"] for r in spec["runs"]]
    if len(set(ids)) != len(ids):
        raise InventoryError("run ids must be unique")
    runs = [_check_run(r, root) for r in spec["runs"]]
    summary = {s: sum(r["evidence_state"] == s for r in runs) for s in STATES}
    return {"inventory_version": "historical_runs_inventory_v1", "spec": spec.get("spec_version"), "rule": spec.get("rule"),
            "generated_utc": datetime.now(timezone.utc).isoformat(), "code_revision": git_state(root, ("src", "scripts", "experiments"))["revision"],
            "summary": summary, "runs": runs}


def write_inventory(record: dict, out_path) -> None:
    write_json(out_path, record)
