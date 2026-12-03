"""Write dist/decision_experiment.ipynb: the Colab notebook for the decision-model calibration experiment (Laya only).

Design spec 2026-10-17. Upload the notebook, dist/decision_bundle.zip and dist/decision_cases.csv to Colab. Nothing
in the notebook downloads anything except the single aggregate result file. Kev is left out because Kev-4B needs more
GPU memory than a free T4 has; the Kev code stays in the package but no notebook cell calls it.

Build the three files from the repository root:
    python scripts/make_decision_data.py            # dist/decision_cases.csv
    python scripts/make_colab_bundle.py dist/decision_bundle.zip
    python scripts/make_decision_notebook.py        # dist/decision_experiment.ipynb
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "dist" / "decision_experiment.ipynb"

CELLS = [
    ("markdown", """# Decision-model calibration experiment: Laya only (internal benchmark)

Runs baseline A and Laya (zero-shot and fine-tuned) on the masked fact summaries and writes **one aggregate file**.
Nothing per-case is saved or downloaded. Kev is not included (it needs more GPU memory than a free T4 has).
Run the cells in order. Do the *smoke* cells first: they use a tiny subset and only check the plumbing. Then run the
full cell **once** (a second run overwrites the first)."""),
    ("markdown", """## 1. Check the GPU
A free T4 is enough for Laya (421M parameters). If no GPU shows, use Runtime > Change runtime type > T4 GPU, then run
this cell again."""),
    ("code", """import subprocess, torch
print(subprocess.run(["nvidia-smi"], capture_output=True, text=True).stdout)
print("torch", torch.__version__, "| cuda", torch.cuda.is_available(),
      "| bf16", torch.cuda.is_available() and torch.cuda.is_bf16_supported())"""),
    ("markdown", """## 2. Upload the files
Select **both** `decision_bundle.zip` and `decision_cases.csv` in the dialog. They land in the Colab working folder
(`/content`)."""),
    ("code", """from google.colab import files
files.upload()
!unzip -q -o decision_bundle.zip
!ls"""),
    ("markdown", "## 3. Install"),
    ("code", "!pip install -q -r requirements.txt laya requests"),
    ("markdown", """## 4. Smoke tests (about 100 training cases, 20 validation, 20 test; one epoch)
Baseline only first. Smoke numbers are noise; the output says SMOKE RUN, NOT A RESULT."""),
    ("code", "!python scripts/run_decision_experiment.py --data decision_cases.csv --out out --smoke"),
    ("markdown", "Laya (zero-shot and fine-tuned). If this fails, send me the last 30 lines of output."),
    ("code", "!python scripts/run_decision_experiment.py --data decision_cases.csv --out out --smoke --arms laya_zero,laya_ft"),
    ("markdown", """## 5. The full run (once)
Fine-tuning takes a while; keep the tab open."""),
    ("code", "!python scripts/run_decision_experiment.py --data decision_cases.csv --out out --arms laya_zero,laya_ft"),
    ("markdown", "## 6. Download the one result file"),
    ("code", """from google.colab import files
files.download("out/decision_experiment.json")"""),
]


def build_notebook() -> dict:
    cells = []
    for kind, source in CELLS:
        cell = {"cell_type": kind, "metadata": {}, "source": source.splitlines(keepends=True)}
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    return {"cells": cells, "metadata": {"accelerator": "GPU", "kernelspec": {"display_name": "Python 3",
            "language": "python", "name": "python3"}}, "nbformat": 4, "nbformat_minor": 5}


def main(argv=None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    out = Path(args[0]) if args else DEFAULT_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(build_notebook(), indent=1), encoding="utf-8")
    print(f"Wrote {out} ({len(CELLS)} cells)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
