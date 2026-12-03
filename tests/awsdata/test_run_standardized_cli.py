import importlib.util
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("run_standardized_v2", ROOT / "scripts" / "run_standardized_v2.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def features(with_status=True):
    rows, i = [], 0
    for court, rate in (("Allahabad High Court", 0.9), ("High Court of Kerala", 0.6)):
        for section in ("IPC:302", "IPC:420"):
            for k in range(40):
                i += 1
                status = "unknown" if k == 0 else "true" if k == 1 else "false"
                row = dict(cnr=f"C{i:05d}", court=court, bench="b", year=2022 + k % 2, decided=pd.Timestamp("2022-05-05") + pd.Timedelta(days=k),
                           mapped="granted" if k / 40 < rate else "denied", bail_type="regular", sections=section, n_chars=900, custody_days=None)
                if with_status:
                    row["cancellation_status"] = status
                rows.append(row)
    return pd.DataFrame(rows)


def run(tmp_path, name, *extra, with_status=True):
    path = tmp_path / "features.parquet"
    features(with_status).to_parquet(path, index=False)
    out = tmp_path / name
    code = script.main(["--features", str(path), "--out", str(out), "--tier-a", str(tmp_path / "none.parquet"), "--profile", "validated4", *extra])
    return code, out


def test_primary_policy_records_the_population_and_the_cancellation_caveat(tmp_path):
    code, out = run(tmp_path, "main")
    assert code == 0
    doc = json.loads((out / "standardized.json").read_text())
    assert doc["population"]["policy"] == "cancellation_screened" and doc["n_eligible"] == doc["population"]["eligible"] == 4 * 38
    assert doc["population"]["excluded"] == {"bail_cancellation_case": 4, "bail_cancellation_unknown": 4}
    text = " ".join(doc["caveats"])
    assert "assumed absent" not in text and "not verified merits-only bail" in text and "cancellation_screened" not in text.split("Inclusion policy:")[0]


def test_includes_unknown_is_a_labelled_different_population(tmp_path):
    code, out = run(tmp_path, "wide", "--policy", "includes_unknown")
    doc = json.loads((out / "standardized.json").read_text())
    assert code == 0 and doc["population"]["policy"] == "includes_unknown" and doc["n_eligible"] == 4 * 39
    assert doc["population"]["unknown_status_admitted"] == 4


def test_a_table_without_status_is_refused_unless_labelled_historical(tmp_path):
    try:
        run(tmp_path, "x", with_status=False)
        raised = False
    except ValueError as error:
        raised = "cancellation_status" in str(error)
    assert raised
    code, out = run(tmp_path, "legacy", "--legacy-assumed-false", with_status=False)
    doc = json.loads((out / "standardized.json").read_text())
    assert code == 0 and doc["population"]["policy"] == "legacy_assumed_false" and "assumed" in " ".join(doc["caveats"])


def test_an_existing_result_is_never_overwritten(tmp_path):
    code, out = run(tmp_path, "main")
    assert code == 0 and run(tmp_path, "main")[0] == 2
