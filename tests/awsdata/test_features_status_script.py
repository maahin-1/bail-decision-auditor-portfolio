import importlib.util
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def load_script():
    spec = importlib.util.spec_from_file_location("features_status_v1", ROOT / "scripts" / "features_status_v1.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def table():
    rows = []
    for i in range(6):
        rows.append(dict(cnr=f"c{i}", court="Orissa High Court", bench="b", year=2022, decided=pd.Timestamp("2022-05-05") + pd.Timedelta(days=i),
                         mapped="granted", bail_type="regular", sections="IPC:302", n_pages=3, n_chars=900, custody_days=None, failed=False,
                         sections_old="IPC:302"))
    return pd.DataFrame(rows)


def status_rows(t):
    states = [("parsed", "false"), ("parsed", "true"), ("parsed", "unknown"), ("pdf_unreadable", "unknown"), ("parsed", "false"), ("parsed", "false")]
    out = t[["cnr", "decided", "bench"]].copy()
    out["extraction_status"] = [s[0] for s in states]
    out["sections_new"] = ["IPC:302", "IPC:302", "IPC:302", None, "IPC:302", "IPC:302"]
    out["cancellation_status"] = [s[1] for s in states]
    out["cancellation_basis"] = ["heading_no_cue"] * 6
    return out


def test_script_writes_versioned_tables_and_explains_count_differences(tmp_path, monkeypatch):
    script = load_script()
    t = table()
    (tmp_path / "src.parquet").parent.mkdir(exist_ok=True)
    t.to_parquet(tmp_path / "src.parquet", index=False)
    status_rows(t).to_parquet(tmp_path / "proceeding_status_v1.parquet", index=False)
    monkeypatch.setattr(script, "AW", tmp_path)
    monkeypatch.setattr(script, "OUT_JSON", tmp_path / "features_status_v1.json")
    monkeypatch.setattr(script, "TABLES", {"src.parquet": "src_status1.parquet"})
    assert script.main() == 0
    out = pd.read_parquet(tmp_path / "src_status1.parquet")
    assert len(out) == 6 and {"extraction_status", "cancellation_status", "section_parser", "reread_status"} <= set(out.columns)
    entry = json.loads((tmp_path / "features_status_v1.json").read_text())["tables"]["src_status1.parquet"]
    pops = entry["populations"]
    assert pops["earlier_assumption_all_merits"]["eligible"] == 6          # the earlier assumption admitted everything
    assert pops["cancellation_screened"]["eligible"] == 3                  # false only
    assert pops["includes_unknown"]["eligible"] == 5 and pops["includes_unknown"]["unknown_admitted"] == 2
    assert pops["cancellation_screened"]["excluded"] == {"bail_cancellation_case": 1, "bail_cancellation_unknown": 2}
    assert pops["earlier_eligible_now_excluded_by_policy"] == 3
    assert pops["earlier_eligible_with_failed_extraction"] == 1             # the unreadable order was counted before
    assert entry["status_by_court"]["Orissa High Court"]["reread_failed"] == 1
    assert script.main() == 2                                              # outputs are never overwritten
