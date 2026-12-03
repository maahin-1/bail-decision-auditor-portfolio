import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from download_data import ILDC_SPLITS, download_bail1200, download_ildc  # noqa: E402


def test_download_ildc_downloads_and_saves_csv_when_dest_missing(tmp_path):
    renamed = {name: MagicMock() for name in ILDC_SPLITS}
    fake_dataset_dict = {}
    for name in ILDC_SPLITS:
        split_mock = MagicMock()
        split_mock.rename_column.return_value = renamed[name]
        fake_dataset_dict[name] = split_mock

    combined = MagicMock()
    final = MagicMock()
    combined.select_columns.return_value = final

    with patch("download_data.load_dataset", return_value=fake_dataset_dict) as mock_load, \
         patch("download_data.concatenate_datasets", return_value=combined) as mock_concat:
        download_ildc(tmp_path)

        mock_load.assert_called_once_with("Exploration-Lab/IL-TUR", "cjpe")
        for name in ILDC_SPLITS:
            fake_dataset_dict[name].rename_column.assert_called_once_with("id", "name")
        mock_concat.assert_called_once_with([renamed[n] for n in ILDC_SPLITS])
        combined.select_columns.assert_called_once_with(["text", "label", "name"])
        final.to_csv.assert_called_once_with(str(tmp_path / "ildc_single.csv"))


def test_download_ildc_skips_when_dest_exists(tmp_path):
    out_path = tmp_path / "ildc_single.csv"
    out_path.write_text("text,label,name\n")
    with patch("download_data.load_dataset") as mock_load:
        download_ildc(tmp_path)
        mock_load.assert_not_called()


def test_download_bail1200_saves_csv(tmp_path):
    fake_dataset = MagicMock()
    fake_dataset.__len__.return_value = 1200
    with patch("download_data.load_dataset", return_value=fake_dataset) as mock_load:
        download_bail1200(tmp_path)
        mock_load.assert_called_once_with(
            "SnehaDeshmukh/IndianBailJudgments-1200", split="train"
        )
        fake_dataset.to_csv.assert_called_once_with(
            str(tmp_path / "indian_bail_judgments.csv")
        )
