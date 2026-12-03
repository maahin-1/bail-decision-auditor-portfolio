import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DEST = ROOT / "dist" / "phase2_bundle.zip"
# Code only. Data and the private docs (PRD, TRD, plans) are deliberately absent.
INCLUDE = [
    "src",
    "tests",
    "scripts/run_phase2.py",
    "scripts/run_representations.py",
    "scripts/run_decision_experiment.py",
    "pytest.ini",
    "requirements.txt",
    "requirements-modeling.txt",
]


def build_bundle(root: Path, dest: Path) -> list:
    names = []
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for entry in INCLUDE:
            path = root / entry
            if not path.exists():
                raise FileNotFoundError(f"bundle entry missing: {entry}")
            files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
            for file in files:
                rel = file.relative_to(root)
                if "__pycache__" in rel.parts or file.suffix == ".pyc":
                    continue
                zf.write(file, rel.as_posix())
                names.append(rel.as_posix())
    return names


if __name__ == "__main__":
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DEST
    members = build_bundle(ROOT, dest)
    print(f"Wrote {dest} ({len(members)} files)")
