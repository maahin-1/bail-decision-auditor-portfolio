"""The recorded protocol of a development/CV experiment, its hash, and the repository state a run is tied to.

The protocol is a JSON file kept in version control and written before the first run (experiments/<id>/protocol.json). Its identity is the
SHA-256 of its canonical JSON (sorted keys, no insignificant whitespace), not of its bytes, so a line-ending conversion by git does not
change it. A run refuses to start from a protocol file that is not committed unchanged, unless the caller says so and the run records it.
"""
import hashlib
import json
import subprocess
from pathlib import Path

REQUIRED_KEYS = ("protocol_id", "protocol_version", "evaluation_label", "dataset", "preprocessing", "grouping", "folds", "models",
                 "metrics", "selection", "persistence", "interpretation_limits")
KNOWN_FAMILIES = ("constant_train_majority", "tfidf_logreg")


class ProtocolError(ValueError):
    """The protocol file is missing something a run depends on, or contradicts itself."""


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canonical_sha256(obj) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def load_protocol(path) -> dict:
    protocol = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_protocol(protocol)
    return protocol


def protocol_sha256(protocol: dict) -> str:
    return canonical_sha256(protocol)


def models_sha256(protocol: dict) -> str:
    """Hash of the model configurations alone: the 'configuration hash' written beside every fitted artifact."""
    return canonical_sha256(protocol["models"])


def validate_protocol(protocol: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in protocol]
    if missing:
        raise ProtocolError(f"protocol is missing {missing}")
    if protocol["dataset"].get("frame_mode") != "validated":
        raise ProtocolError("this protocol family admits data only through the validated frame (frame_mode must be 'validated')")
    if protocol["metrics"]["primary"]["name"] != "macro_f1":
        raise ProtocolError("the primary metric must be macro_f1")
    models = protocol["models"]
    ids = [m["id"] for m in models]
    if len(set(ids)) != len(ids) or not ids:
        raise ProtocolError("model ids must be present and unique")
    ranks = [m["complexity_rank"] for m in models]
    if len(set(ranks)) != len(ranks):
        raise ProtocolError("complexity_rank must be unique so that a tie can be broken")
    for model in models:
        if model["family"] not in KNOWN_FAMILIES:
            raise ProtocolError(f"unknown model family {model['family']!r}")
    folds = protocol["folds"]
    if int(folds["n_splits"]) < 2:
        raise ProtocolError("folds.n_splits must be at least 2")
    if float(protocol["selection"]["tie_tolerance"]) < 0:
        raise ProtocolError("selection.tie_tolerance must not be negative")


def _git(repo: Path, *args, strip: bool = True) -> str | None:
    try:
        done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.strip() if strip else done.stdout


def git_state(repo, tracked_paths) -> dict:
    """HEAD and whether the code and protocol paths differ from it. Untracked private documents elsewhere in the tree are not looked at:
    only `tracked_paths` count, because those are what a run's results depend on."""
    repo = Path(repo)
    head = _git(repo, "rev-parse", "HEAD")
    if head is None:
        return {"revision": None, "clean_for_run": None, "changed_paths": [], "note": "not a git checkout, or git is unavailable"}
    status = _git(repo, "status", "--porcelain", "--", *tracked_paths, strip=False) or ""   # the first column is a space: do not strip
    changed = sorted(line[3:] for line in status.splitlines() if line.strip())
    return {"revision": head, "clean_for_run": not changed, "changed_paths": changed}


def protocol_commit_state(protocol_path, repo) -> dict:
    """Is the protocol file in HEAD, and is it unchanged since? A run's results are only 'pre-registered' if it is."""
    repo, protocol_path = Path(repo), Path(protocol_path)
    try:
        rel = protocol_path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return {"tracked": False, "unchanged_since_commit": False, "path": str(protocol_path), "note": "protocol file is outside the repository"}
    tracked = _git(repo, "ls-files", "--error-unmatch", rel) is not None
    if not tracked:
        return {"tracked": False, "unchanged_since_commit": False, "path": rel}
    committed = _git(repo, "show", f"HEAD:{rel}")
    unchanged = False
    if committed is not None:
        try:
            unchanged = canonical_sha256(json.loads(committed)) == canonical_sha256(json.loads(protocol_path.read_text(encoding="utf-8")))
        except ValueError:
            unchanged = False
    first = _git(repo, "log", "--diff-filter=A", "--format=%H %cI", "--", rel)
    return {"tracked": True, "unchanged_since_commit": unchanged, "path": rel,
            "first_commit": (first.splitlines()[-1] if first else None)}
