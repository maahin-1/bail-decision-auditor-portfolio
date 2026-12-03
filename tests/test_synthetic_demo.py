"""The synthetic end-to-end demonstration: it must run without private files, must say loudly that its data are invented, and must verify what it saved."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_synthetic_demo_trains_saves_reloads_and_replays_and_labels_its_data_as_invented(tmp_path):
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "run_synthetic_demo.py"), "--out", str(tmp_path / "demo"), "--rows", "90"],
                          capture_output=True, text=True, cwd=ROOT)
    assert done.returncode == 0, done.stdout + done.stderr
    out = done.stdout
    assert out.count("SYNTHETIC DATA: invented text and labels") == 2                     # said before and after the numbers
    assert out.count("[synthetic]") == 3 and "saved pipelines reloaded and replayed: yes" in out and "fold pipelines checked: 15" in out
    assert "accuracy of the real" not in out.lower()
    assert (tmp_path / "demo" / "runs" / "registry.json").is_file()
    again = subprocess.run([sys.executable, str(ROOT / "scripts" / "run_synthetic_demo.py"), "--out", str(tmp_path / "demo"), "--rows", "90"],
                           capture_output=True, text=True, cwd=ROOT)
    assert again.returncode == 0, again.stdout + again.stderr                                  # a folder the demo made may be recreated


def test_the_synthetic_demo_refuses_to_delete_a_folder_it_did_not_make(tmp_path):
    keep = tmp_path / "mine"
    keep.mkdir()
    (keep / "important.txt").write_text("do not delete", encoding="utf-8")
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "run_synthetic_demo.py"), "--out", str(keep)], capture_output=True, text=True, cwd=ROOT)
    assert done.returncode == 2 and "not made by this demo" in done.stderr
    assert (keep / "important.txt").read_text(encoding="utf-8") == "do not delete"
