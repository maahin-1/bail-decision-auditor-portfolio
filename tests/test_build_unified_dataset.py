import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from build_unified_dataset import main  # noqa: E402

FIXTURES = os.path.join(
    os.path.dirname(__file__), "ingestion", "fixtures"
)
ILDC_FIXTURE = os.path.join(FIXTURES, "ildc_sample.csv")
BAIL1200_FIXTURE = os.path.join(FIXTURES, "bail1200_sample.csv")


def test_main_writes_unified_csv(tmp_path):
    output_path = tmp_path / "unified_cases.csv"
    df = main(
        ildc_csv_path=ILDC_FIXTURE,
        bail1200_csv_path=BAIL1200_FIXTURE,
        output_path=str(output_path),
    )
    assert output_path.exists()
    assert len(df) == 7

    import pandas as pd

    written = pd.read_csv(output_path)
    assert len(written) == 7
    assert set(written["source_dataset"]) == {"ildc", "bail1200"}
