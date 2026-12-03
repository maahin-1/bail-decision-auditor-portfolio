"""Hashing, pickled-pipeline persistence with a checksum gate, a bundle manifest and a small local JSON registry.

A joblib/pickle file can execute code when it is loaded. Every load here compares the file's SHA-256 with a recorded value first and
refuses on a mismatch (or a missing sidecar). The recorded values live in the same directory as the files, so this catches corruption and
accidental edits, not a person who can rewrite the whole directory; `workflow.verify_run` therefore checks the bundle manifest first,
refuses to load anything when it fails, and compares the manifest's hash with the registry copy kept outside the bundle when one is given.
The artifacts are meant to stay private and be loaded only from a bundle that verifies.
"""
import hashlib
import json
import os
import platform
import sys
from pathlib import Path

import joblib


class ArtifactError(RuntimeError):
    """An artifact is missing, its checksum does not match, or a registry/bundle record is inconsistent."""


def sha256_file(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=_json_default) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _json_default(value):
    try:
        import numpy as np
        if isinstance(value, np.integer):
            return int(value)
        if isinstance(value, np.floating):
            return float(value)
        if isinstance(value, np.ndarray):
            return value.tolist()
    except ImportError:  # pragma: no cover
        pass
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def save_pipeline(pipeline, path, metadata: dict) -> dict:
    """Write the fitted pipeline and a sidecar `<path>.meta.json` that carries `metadata` plus the file's checksum. Returns the entry
    (path, sha256, bytes) for the bundle manifest."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, path, compress=3)
    checksum = sha256_file(path)
    write_json(path.with_name(path.name + ".meta.json"), {**metadata, "artifact_file": path.name, "artifact_sha256": checksum,
                                                          "artifact_bytes": path.stat().st_size})
    return {"path": path.name, "sha256": checksum, "bytes": path.stat().st_size}


def load_pipeline(path, expected_sha256: str):
    """Load a pipeline after checking its checksum against `expected_sha256` and against its sidecar. Refuses on any mismatch."""
    path = Path(path)
    if not path.is_file():
        raise ArtifactError(f"missing model artifact {path}")
    actual = sha256_file(path)
    if actual != expected_sha256:
        raise ArtifactError(f"{path.name}: checksum {actual[:12]} differs from the recorded {expected_sha256[:12]}; refusing to load")
    sidecar = path.with_name(path.name + ".meta.json")
    if not sidecar.is_file():
        raise ArtifactError(f"{path.name}: the metadata sidecar is missing; refusing to load")
    if read_json(sidecar).get("artifact_sha256") != actual:
        raise ArtifactError(f"{path.name}: the sidecar records a different checksum; refusing to load")
    # Safe only because of the gate above: joblib/pickle can execute code, so a file is loaded only when its SHA-256 equals a value
    # recorded by the run that wrote it, from a private bundle. Never load a model file from an unverified source.
    return joblib.load(path)


def manifest_of(root, exclude=("bundle_manifest.json",)) -> list[dict]:
    """sha256 and size of every file under `root`, by relative POSIX path, sorted."""
    root = Path(root)
    entries = []
    for file in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = file.relative_to(root).as_posix()
        if rel in exclude:
            continue
        entries.append({"path": rel, "sha256": sha256_file(file), "bytes": file.stat().st_size})
    return entries


def verify_manifest(root, entries: list[dict], exclude=("bundle_manifest.json",)) -> dict:
    """Compare a recorded manifest with the files now on disk: changed, missing and unexpected files."""
    root = Path(root)
    recorded = {e["path"]: e for e in entries}
    present = {e["path"]: e for e in manifest_of(root, exclude)}
    changed = sorted(p for p in recorded if p in present and present[p]["sha256"] != recorded[p]["sha256"])
    missing = sorted(p for p in recorded if p not in present)
    unexpected = sorted(p for p in present if p not in recorded)
    return {"ok": not (changed or missing or unexpected), "files": len(recorded), "changed": changed, "missing": missing,
            "unexpected": unexpected}


def environment_record() -> dict:
    """Python and library versions and the CPU/OS description of the machine that ran the experiment. No host name or user name."""
    import numpy
    import pandas
    import scipy
    import sklearn
    record = {"python": sys.version.split()[0], "implementation": platform.python_implementation(), "platform": platform.platform(),
              "machine": platform.machine(), "processor": platform.processor(), "cpu_count": os.cpu_count(),
              "scikit_learn": sklearn.__version__, "numpy": numpy.__version__, "pandas": pandas.__version__, "scipy": scipy.__version__,
              "joblib": joblib.__version__, "gpu_used": False}
    for name in ("pyarrow", "matplotlib"):
        try:
            record[name] = __import__(name).__version__
        except ImportError:
            record[name] = None
    return record


class Registry:
    """A local JSON list of runs (`registry.json`). Not a tracking server: one file, rewritten atomically."""
    SCHEMA = "local_experiment_registry_v1"

    def __init__(self, path):
        self.path = Path(path)

    def load(self) -> dict:
        if not self.path.is_file():
            return {"schema": self.SCHEMA, "runs": []}
        data = read_json(self.path)
        if data.get("schema") != self.SCHEMA:
            raise ArtifactError(f"{self.path} is not a {self.SCHEMA} file")
        return data

    def add(self, entry: dict) -> None:
        data = self.load()
        if any(r["run_id"] == entry["run_id"] for r in data["runs"]):
            raise ArtifactError(f"run {entry['run_id']} is already registered")
        data["runs"].append(entry)
        write_json(self.path, data)
