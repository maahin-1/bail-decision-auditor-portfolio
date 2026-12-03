"""Downloads ILDC and IndianBailJudgments-1200 into data/raw/.

Usage:
    python scripts/download_data.py

ILDC_single is not hosted directly in the Exploration-Lab/CJPE git repo (that
repo only has a README pointing elsewhere) - it's distributed via the IL-TUR
benchmark on Hugging Face, which is a gated dataset. Access must be requested
and approved at https://huggingface.co/datasets/Exploration-Lab/IL-TUR before
this will work, and `hf auth login` must be run first.
"""
from pathlib import Path

from datasets import concatenate_datasets, load_dataset

DEFAULT_RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

# ILDC_single's own README documents 5,082/994/1,517 train/dev/test rows, but
# IL-TUR's "single_dev" split has 2,511 rows, not 994 - a real discrepancy
# between the original dataset's documentation and its IL-TUR repackaging.
# train and test counts match exactly (5,082 and 1,517), and the first
# training row matches the original README's own example verbatim, so this
# is genuinely the same corpus - just note the dev-split count mismatch
# rather than silently presenting it as identical.
ILDC_SPLITS = ("single_train", "single_dev", "test")


def download_ildc(raw_dir: Path) -> None:
    out_path = raw_dir / "ildc_single.csv"
    if out_path.exists():
        print(f"ILDC already downloaded at {out_path}, skipping.")
        return
    raw_dir.mkdir(parents=True, exist_ok=True)
    dataset = load_dataset("Exploration-Lab/IL-TUR", "cjpe")
    splits = [dataset[name].rename_column("id", "name") for name in ILDC_SPLITS]
    combined = concatenate_datasets(splits).select_columns(["text", "label", "name"])
    combined.to_csv(str(out_path))
    print(f"Saved ILDC_single ({len(combined)} rows) to {out_path}.")


def download_bail1200(raw_dir: Path) -> None:
    raw_dir.mkdir(parents=True, exist_ok=True)
    dataset = load_dataset("SnehaDeshmukh/IndianBailJudgments-1200", split="train")
    out_path = raw_dir / "indian_bail_judgments.csv"
    dataset.to_csv(str(out_path))
    print(f"Saved IndianBailJudgments-1200 to {out_path} ({len(dataset)} rows).")


if __name__ == "__main__":
    download_ildc(DEFAULT_RAW_DIR)
    download_bail1200(DEFAULT_RAW_DIR)
