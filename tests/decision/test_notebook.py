import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts"))

import make_decision_notebook  # noqa: E402


def test_notebook_is_valid_and_downloads_only_the_aggregate_file(tmp_path):
    out = tmp_path / "n.ipynb"
    assert make_decision_notebook.main([str(out)]) == 0
    nb = json.loads(out.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4 and all(c["cell_type"] in ("markdown", "code") for c in nb["cells"])
    code = "\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    assert code.count("files.download(") == 1 and 'files.download("out/decision_experiment.json")' in code
    for needle in ("--smoke", "--arms laya_zero,laya_ft", "is_bf16_supported", "decision_bundle.zip"):
        assert needle in code
    assert "kev" not in code.lower()
    assert "api_key" not in code.lower() and "token" not in code.lower()
