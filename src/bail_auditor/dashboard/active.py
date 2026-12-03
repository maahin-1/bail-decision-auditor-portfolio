"""Immutable release directories and one active pointer for the dashboard data (spec 2026-11-12, immutable assets).

A finished build (bundle, manifest and optional orders file) is copied into `releases/<release_id>-<content_id>/`, where
content_id hashes the three files' own hashes. The directory name therefore names its exact contents: a release is never
rewritten, the same content published twice is a no-op, and different content gets a different directory. The only mutable
file is `active.json`, written atomically, which names the release the page should load and lists each file's SHA-256 and
size. The client fetches `active.json`, then only files under that release directory, verifies each hash, and keeps its
existing release-id checks across the three files. Older release directories stay in place for rollback.
"""
import hashlib
import json
import os
import shutil
from pathlib import Path

ACTIVE = "active.json"
RELEASES = "releases"
SCHEMA = 1
FILES = {"bundle": "bundle.json", "manifest": "manifest.json", "orders": "orders.json"}


class ActiveError(Exception):
    """A release cannot be published, or the active release does not match its files."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dump(doc: dict) -> bytes:
    return (json.dumps(doc, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _read_staged(staging: Path) -> dict:
    files = {}
    for key, name in FILES.items():
        path = staging / name
        if path.is_file():
            files[key] = path.read_bytes()
    if "bundle" not in files or "manifest" not in files:
        raise ActiveError(f"{staging} must hold bundle.json and manifest.json")
    return files


def publish_release(staging, data_dir) -> dict:
    """Copy a staged build into an immutable release directory and make it the active release. Returns the active record."""
    staging, data_dir = Path(staging), Path(data_dir)
    files = _read_staged(staging)
    manifest = json.loads(files["manifest"])
    bundle_release = json.loads(files["bundle"])["meta"]["release"]
    release_id = manifest.get("release_id")
    if not release_id or release_id != bundle_release.get("id"):
        raise ActiveError("the bundle and its manifest do not carry the same release id")
    if manifest.get("bundle_sha256") != _sha256(files["bundle"]):
        raise ActiveError("the manifest does not match the bundle file")
    if ("orders" in files) != bool(manifest.get("orders_sha256")):
        raise ActiveError("the manifest and the staged files disagree about the orders file")
    if "orders" in files and manifest["orders_sha256"] != _sha256(files["orders"]):
        raise ActiveError("the manifest does not match the orders file")
    if "orders" in files and json.loads(files["orders"]).get("release_id") != release_id:
        raise ActiveError("the orders file does not carry this release id")
    hashes = {key: _sha256(data) for key, data in files.items()}
    content_id = _sha256(json.dumps(hashes, sort_keys=True).encode("utf-8"))[:12]
    name = f"{release_id}-{content_id}"
    target = data_dir / RELEASES / name
    if target.exists():
        for key, data in files.items():
            if (target / FILES[key]).read_bytes() != data:
                raise ActiveError(f"release {name} already exists with different content; refusing to rewrite an immutable release")
    else:
        part = target.with_name(name + ".part")
        shutil.rmtree(part, ignore_errors=True)
        part.mkdir(parents=True)
        for key, data in files.items():
            (part / FILES[key]).write_bytes(data)
        os.replace(part, target)
    active = {"schema": SCHEMA, "release_id": release_id, "profile": manifest.get("profile"), "path": f"{RELEASES}/{name}",
              "files": {key: {"path": FILES[key], "sha256": hashes[key], "bytes": len(files[key])} for key in files}}
    _atomic(data_dir / ACTIVE, _dump(active))
    return active


def read_active(data_dir) -> dict:
    path = Path(data_dir) / ACTIVE
    if not path.is_file():
        raise ActiveError(f"{path} does not exist; build with scripts/build_dashboard_data.py")
    return json.loads(path.read_text(encoding="utf-8"))


def release_dir(data_dir, active: dict | None = None) -> Path:
    active = active or read_active(data_dir)
    return Path(data_dir) / active["path"]


def verify_active(data_dir) -> list[str]:
    """Problems with the active release (empty = every file is present, matches its recorded hash and carries the release id)."""
    problems = []
    try:
        active = read_active(data_dir)
    except (ActiveError, ValueError) as error:
        return [str(error)]
    directory = release_dir(data_dir, active)
    docs = {}
    for key, entry in active.get("files", {}).items():
        path = directory / entry["path"]
        if not path.is_file():
            problems.append(f"{key}: {path} is missing")
            continue
        data = path.read_bytes()
        if _sha256(data) != entry["sha256"] or len(data) != entry["bytes"]:
            problems.append(f"{key}: the file does not match the hash recorded in {ACTIVE}")
            continue
        docs[key] = json.loads(data)
    if "bundle" in docs and docs["bundle"]["meta"]["release"]["id"] != active["release_id"]:
        problems.append("bundle: carries a different release id from the active record")
    if "manifest" in docs and docs["manifest"].get("release_id") != active["release_id"]:
        problems.append("manifest: carries a different release id from the active record")
    if "orders" in docs and docs["orders"].get("release_id") != active["release_id"]:
        problems.append("orders: carries a different release id from the active record")
    return problems


def load_active_json(data_dir, key: str):
    """The parsed bundle/manifest/orders of the active release (None if that file is not part of it). Verifies first."""
    problems = verify_active(data_dir)
    if problems:
        raise ActiveError("; ".join(problems))
    active = read_active(data_dir)
    if key not in active["files"]:
        return None
    return json.loads((release_dir(data_dir, active) / active["files"][key]["path"]).read_text(encoding="utf-8"))
