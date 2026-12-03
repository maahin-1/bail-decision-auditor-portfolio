"""Install the committed PUBLIC dashboard snapshot (public_snapshot/data) as the data the dashboard reads (dashboard/public/data).

  python scripts/install_public_snapshot.py                    # verify, then copy into dashboard/public/data
  python scripts/install_public_snapshot.py --target DIR       # install somewhere else (the folder is created)

Needs no private files. It verifies the snapshot first (every file against the hash recorded in active.json, then the snapshot's key-path
schema and content checks), stages a full copy beside the target and verifies that copy, moves the verified release folder into place,
checks the placed bytes against the pointer, and only then replaces active.json. It refuses to replace a different active release already in
the target unless --force is given, so a maintainer's local research release is never overwritten by accident, and it never rewrites a
release folder that already exists. After installing:  cd dashboard && npm ci && npm run build, then
python scripts/serve_dashboard.py  and open http://127.0.0.1:8770/#/case-study
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.dashboard.active import read_active  # noqa: E402
from bail_auditor.dashboard.public_snapshot import verify_public_release  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", default=str(ROOT / "public_snapshot" / "data"))
    parser.add_argument("--target", default=str(ROOT / "dashboard" / "public" / "data"))
    parser.add_argument("--force", action="store_true", help="replace a different active release in the target")
    args = parser.parse_args(argv)
    source, target = Path(args.source), Path(args.target)
    problems = verify_public_release(source)
    if problems:
        print("REFUSED: the public snapshot does not verify: " + "; ".join(problems[:5]), file=sys.stderr)
        return 2
    active = read_active(source)
    existing = target / "active.json"
    if existing.is_file() and not args.force:
        current = json.loads(existing.read_text(encoding="utf-8"))
        if current.get("path") != active["path"]:
            print(f"REFUSED: {target} already has a different active release ({current.get('path')}). Use --force to replace it, or --target for another folder.",
                  file=sys.stderr)
            return 2
    release = active["path"]
    target.mkdir(parents=True, exist_ok=True)
    # Stage a complete copy (beside the target when it can be written there), verify THAT copy, and move the verified release folder into
    # place, so the bytes that get activated are the bytes that were verified. The bytes at the final location are then checked against the
    # pending pointer once more before active.json is replaced. A release folder that already exists is immutable: it is never rewritten, and
    # a folder is only ever removed by this run if this run created it.
    staging = _make_staging(target)
    created = None
    try:
        stage = staging / "data"
        shutil.copytree(source, stage)
        problems = verify_public_release(stage)
        if problems:
            print("REFUSED: the staged copy does not verify: " + "; ".join(problems[:5]), file=sys.stderr)
            return 2
        final = target / release
        (target / "releases").mkdir(exist_ok=True)
        if final.exists() or final.is_symlink():
            try:
                differences = _differences(stage / release, final) if final.is_dir() and not final.is_symlink() else ["it is not a folder"]
            except OSError as error:
                differences = [f"it could not be read: {error}"]
            if differences:
                print(f"REFUSED: {final} already exists and differs from the snapshot ({differences[0]}). An existing release folder is never rewritten; "
                      "remove that folder yourself and run the installer again.", file=sys.stderr)
                return 2
        else:
            try:
                _place_release(stage / release, final)
                created = final
            except FileExistsError:
                print(f"REFUSED: {final} appeared while the installer was running (another installer?). Nothing was changed; run it again.", file=sys.stderr)
                return 2
            except OSError as error:
                _remove_tree(final)
                print(f"REFUSED: the verified release could not be placed in {target}: {error}", file=sys.stderr)
                return 2
        problems = _installed_problems(final, active)
        if problems:
            if created:
                _remove_tree(created)
            print("REFUSED: the installed release does not match the snapshot's pointer: " + "; ".join(problems[:5]), file=sys.stderr)
            return 2
        pending = target / "active.json.part"
        try:
            shutil.copyfile(stage / "active.json", pending)
            _replace_with_retry(pending, existing)
        except OSError as error:
            if created:
                _remove_tree(created)
            print(f"REFUSED: the active pointer in {target} could not be replaced ({error}); the previous pointer is unchanged.", file=sys.stderr)
            return 2
    finally:
        _remove_tree(staging, warn=True)
        try:
            (target / "active.json.part").unlink(missing_ok=True)
        except OSError:
            pass
    print(json.dumps({"installed": str(target), "active": release, "profile": active["profile"], "release_id": active["release_id"]}))
    return 0


def _make_staging(target: Path) -> Path:
    """A scratch folder on the target's volume if the target's parent can be written, otherwise in the system temp folder."""
    try:
        return Path(tempfile.mkdtemp(prefix=".snapshot-staging-", dir=target.parent))
    except OSError:
        return Path(tempfile.mkdtemp(prefix="snapshot-staging-"))


def _replace_with_retry(source: Path, destination: Path) -> None:
    """os.replace, retried when Windows refuses it (another process, such as an indexer, a scanner or the dashboard server, may still hold the path)."""
    for attempt in range(5):
        try:
            os.replace(source, destination)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.2 * (attempt + 1))


def _remove_tree(path: Path, warn: bool = False) -> None:
    for attempt in range(5):
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            return
        time.sleep(0.2 * (attempt + 1))
    if warn:
        print(f"WARNING: could not remove the scratch folder {path}; delete it yourself.", file=sys.stderr)


def _place_release(staged: Path, final: Path) -> None:
    """Move the verified release folder into the target (a rename on one volume, so normally no second copy of the bytes is made).
    If the rename is refused (Windows holding a folder it has only just written, or a target on another volume) the folder is copied instead. The
    caller re-checks whatever ends up at `final` against the pointer either way, so a copy is never activated unverified. Raises
    FileExistsError, without touching anything, if `final` is already there."""
    if final.exists() or final.is_symlink():
        raise FileExistsError(str(final))
    try:
        _replace_with_retry(staged, final)
    except OSError:
        shutil.copytree(staged, final)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _installed_problems(release_folder: Path, active: dict) -> list:
    """The release folder as installed against the hashes and sizes in the pointer that is about to become active."""
    problems = []
    for key, entry in active["files"].items():
        path = release_folder / entry["path"]
        if not path.is_file():
            problems.append(f"{key}: {path.name} is missing")
        elif path.stat().st_size != entry["bytes"] or _sha256(path) != entry["sha256"]:
            problems.append(f"{key}: {path.name} does not match the hash in the pointer")
    present = sorted(p.name for p in release_folder.iterdir())
    listed = sorted(entry["path"] for entry in active["files"].values())
    if present != listed:
        problems.append(f"the release folder holds {present}, expected {listed}")
    return problems


def _differences(left: Path, right: Path) -> list:
    names = sorted({p.name for p in left.iterdir()} | {p.name for p in right.iterdir()})
    return [f"{name} differs" for name in names if not (left / name).is_file() or not (right / name).is_file()
            or (left / name).read_bytes() != (right / name).read_bytes()]


if __name__ == "__main__":
    sys.exit(main())
