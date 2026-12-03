import numpy as np

from bail_auditor.audit.ipc import AUXILIARY, ipc_bases, substantive


def test_parses_bare_numbers_and_explicit_ipc_and_uppercases_suffix():
    assert ipc_bases("302;34;120b;506(2);498A") == ["120B", "302", "34", "498A", "506"]
    assert ipc_bases("302 IPC;34 IPC") == ["302", "34"]


def test_drops_crpc_other_acts_and_out_of_range_numbers():
    assert ipc_bases("439 CrPC;161 CrPC") == []
    assert ipc_bases("600;512;0") == []
    assert ipc_bases("25 Arms Act") == []


def test_non_string_is_empty():
    assert ipc_bases(np.nan) == []
    assert ipc_bases(None) == []


def test_substantive_removes_auxiliary_sections():
    assert "34" in AUXILIARY and "120B" in AUXILIARY
    assert substantive(["120B", "302", "34"]) == ["302"]
