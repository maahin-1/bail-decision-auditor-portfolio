import pandas as pd
import pytest

from bail_auditor.awsdata.resection import ResectionError, apply_new_sections


def table():
    return pd.DataFrame({
        "cnr": ["a", "b", "c"], "decided": pd.to_datetime(["2022-01-01"] * 3), "bench": ["x", "x", "x"],
        "court": ["Kerala", "Kerala", "Jharkhand"], "sections": ["IPC:302", "", "IPC:379"], "mapped": ["granted"] * 3,
    })


def new(values):
    return pd.DataFrame({"cnr": ["a", "b", "c"], "decided": pd.to_datetime(["2022-01-01"] * 3), "bench": ["x"] * 3,
                         "new_sections": values})


def test_only_reread_orders_change_and_the_old_value_is_kept():
    out, counts = apply_new_sections(table(), new([None, "IPC:420", None]))
    assert list(out["sections"]) == ["IPC:302", "IPC:420", "IPC:379"]
    assert list(out["sections_old"]) == ["IPC:302", "", "IPC:379"]
    assert counts["Kerala"] == {"orders": 2, "reread": 1, "not_reread": 1, "category_before": 0.5, "category_after": 1.0,
                                "gained": 1, "lost": 0}
    assert counts["Jharkhand"]["not_reread"] == 1


def test_other_columns_are_untouched():
    out, _ = apply_new_sections(table(), new(["IPC:1", "IPC:2", "IPC:3"]))
    assert list(out["mapped"]) == ["granted"] * 3 and list(out["court"]) == ["Kerala", "Kerala", "Jharkhand"]


def test_refuses_a_reread_table_with_a_repeated_order_key():
    dup = pd.concat([new([None, None, None]), new([None, None, None]).head(1)])
    with pytest.raises(ResectionError):
        apply_new_sections(table(), dup)
