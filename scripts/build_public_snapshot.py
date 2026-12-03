"""Derive the PUBLIC, aggregate-only dashboard snapshot from a verified local release (see src/bail_auditor/dashboard/public_snapshot.py).

  python scripts/build_public_snapshot.py                 # local release dashboard/public/data  ->  public_snapshot/data  (a new immutable release)
  python scripts/build_public_snapshot.py --verify        # check public_snapshot/data against the schema and content checks only
  python scripts/build_public_snapshot.py --write-schema  # rewrite the key-path schema from the local release, for review before commit

Needs the local research release (built from private inputs), so it is a maintainer step. A public clone does not run it: it installs the
committed snapshot with scripts/install_public_snapshot.py. Exit code 2 and nothing written if the source does not verify or a check fails.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.dashboard.public_snapshot import (SnapshotError, build_public_snapshot, verify_public_release,  # noqa: E402
                                                    write_schema)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", default=str(ROOT / "dashboard" / "public" / "data"), help="the verified local data folder (active.json and releases/)")
    parser.add_argument("--out", default=str(ROOT / "public_snapshot" / "data"))
    parser.add_argument("--verify", action="store_true", help="only verify --out")
    parser.add_argument("--write-schema", action="store_true", help="rewrite public_snapshot_schema_v1.json from --source (review the diff)")
    args = parser.parse_args(argv)
    try:
        if args.verify:
            problems = verify_public_release(args.out)
            if problems:
                print("REFUSED: " + "; ".join(problems[:8]), file=sys.stderr)
                return 2
            print(json.dumps({"verified": args.out}))
            return 0
        if args.write_schema:
            doc = write_schema(args.source)
            print(json.dumps({"schema_paths": len(doc["paths"]), "dynamic": doc["dynamic"]}))
            return 0
        staging = Path(args.out) / ".staging"
        shutil.rmtree(staging, ignore_errors=True)
        try:
            result = build_public_snapshot(args.source, args.out, staging)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        problems = verify_public_release(args.out)
        if problems:
            print("REFUSED: " + "; ".join(problems[:8]), file=sys.stderr)
            return 2
        print(json.dumps(result, indent=2))
        return 0
    except (SnapshotError, FileNotFoundError, KeyError, ValueError, OSError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
