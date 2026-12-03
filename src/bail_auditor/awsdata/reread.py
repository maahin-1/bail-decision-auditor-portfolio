"""Run a slow per-item function over many items with progress, failure counts and resumable checkpoints (spec 2026-11-12, F).

Items are split into fixed chunks. Each finished chunk is written to its own file; a rerun skips a chunk whose file exists and
refuses to resume when the chunk size or the items changed (the directory's meta file names the hash of the items). The function
should return a failure record rather than raise; a worker that raises anyway is counted as a failure and the run continues.
"""
import hashlib
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path


class CheckpointMismatch(Exception):
    """The checkpoint directory belongs to a different set of items or chunk size."""


def _items_hash(items: list) -> str:
    return hashlib.sha256("\n".join(map(str, items)).encode("utf-8")).hexdigest()


class _Safe:
    """Picklable wrapper so a worker exception becomes a counted failure."""
    def __init__(self, fn):
        self.fn = fn

    def __call__(self, item):
        try:
            return self.fn(item), False
        except Exception as error:
            return {"error": type(error).__name__}, True


def run_chunked(items: list, fn, checkpoint_dir, *, chunk: int = 2000, workers: int = 6, report=print, clock=time.monotonic) -> tuple[list, int]:
    """(results in item order, failure count). `report` gets one line per chunk: processed/total, elapsed, failures, rate, ETA."""
    directory = Path(checkpoint_dir)
    directory.mkdir(parents=True, exist_ok=True)
    meta_path = directory / "meta.json"
    meta = {"items_sha256": _items_hash(items), "n_items": len(items), "chunk": chunk}
    if meta_path.exists():
        if json.loads(meta_path.read_text(encoding="utf-8")) != meta:
            raise CheckpointMismatch(f"{directory} was made for different items or chunk size; use a new directory")
    else:
        meta_path.write_text(json.dumps(meta), encoding="utf-8")
    started, done_fresh, failures, results = clock(), 0, 0, []
    safe = _Safe(fn)
    pool = ProcessPoolExecutor(workers) if workers > 1 else None
    try:
        for index, start in enumerate(range(0, len(items), chunk)):
            part = items[start:start + chunk]
            path = directory / f"chunk_{index:05d}.json"
            if path.exists():
                saved = json.loads(path.read_text(encoding="utf-8"))
                failures += saved["failures"]
                results.extend(saved["results"])
                continue
            pairs = list(pool.map(safe, part, chunksize=max(1, len(part) // (workers * 4)))) if pool else [safe(item) for item in part]
            chunk_failures = sum(1 for _, failed in pairs if failed)
            values = [value for value, _ in pairs]
            tmp = path.with_name(path.name + ".part")
            tmp.write_text(json.dumps({"failures": chunk_failures, "results": values}, default=str), encoding="utf-8")
            tmp.replace(path)
            failures += chunk_failures
            results.extend(values)
            done_fresh += len(part)
            elapsed = clock() - started
            rate = done_fresh / elapsed if elapsed > 0 else 0.0
            report(f"{len(results):,}/{len(items):,} processed; elapsed {elapsed:,.0f}s; failures {failures:,}; "
                   f"{rate:,.1f}/s; eta {(len(items) - len(results)) / rate if rate else 0:,.0f}s")
    finally:
        if pool:
            pool.shutdown()
    return results, failures
