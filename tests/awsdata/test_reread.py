import json

import pytest

from bail_auditor.awsdata.reread import CheckpointMismatch, run_chunked


def double(x):
    if x == 7:
        raise RuntimeError("bad item")
    return x * 2


def test_results_in_order_with_failures_counted(tmp_path):
    lines = []
    results, failures = run_chunked(list(range(10)), double, tmp_path / "c", chunk=4, workers=1, report=lines.append)
    assert [r for i, r in enumerate(results) if i != 7] == [i * 2 for i in range(10) if i != 7]
    assert results[7] == {"error": "RuntimeError"} and failures == 1
    assert len(lines) == 3 and lines[-1].startswith("10/10 processed") and "failures 1" in lines[-1] and "elapsed" in lines[-1]


def test_a_rerun_resumes_from_finished_chunks(tmp_path):
    items = list(range(10))
    run_chunked(items, double, tmp_path / "c", chunk=4, workers=1, report=lambda m: None)
    (tmp_path / "c" / "chunk_00002.json").unlink()            # the last chunk was never finished
    calls = []

    def counting(x):
        calls.append(x)
        return double(x)
    results, failures = run_chunked(items, counting, tmp_path / "c", chunk=4, workers=1, report=lambda m: None)
    assert calls == [8, 9] and len(results) == 10 and failures == 1


def test_changed_items_or_chunk_size_refuse_to_resume(tmp_path):
    run_chunked([1, 2, 3], double, tmp_path / "c", chunk=2, workers=1, report=lambda m: None)
    with pytest.raises(CheckpointMismatch):
        run_chunked([1, 2, 4], double, tmp_path / "c", chunk=2, workers=1, report=lambda m: None)
    with pytest.raises(CheckpointMismatch):
        run_chunked([1, 2, 3], double, tmp_path / "c", chunk=3, workers=1, report=lambda m: None)


def test_workers_run_in_a_pool(tmp_path):
    results, failures = run_chunked([1, 2, 3, 4], abs, tmp_path / "c", chunk=2, workers=2, report=lambda m: None)
    assert results == [1, 2, 3, 4] and failures == 0
    assert json.loads((tmp_path / "c" / "meta.json").read_text())["n_items"] == 4
