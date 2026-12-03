"""Model arms that run on Colab (design spec section 3). Heavy imports happen inside the functions so this module,
and the parsing helpers the tests cover, import anywhere. The GPU paths cannot run on the development machine
(GTX 1650, CPU-only PyTorch); they are exercised by the notebook's smoke run.
"""
import contextlib
import gc
import json
import os
import signal
import socket
import subprocess
import time
from pathlib import Path

from .data import QUESTION_ID, QUESTION_TEXT, jsonl_rows

KEV_REPO = "jaredpalmer/kev-4b"
KEV_BASE = "Qwen/Qwen3.5-4B-Base"
LAYA_REPO = "convaiinnovations/laya"


def kev_jsonl_rows(frame) -> list:
    """Kev training rows carry the label inside each question."""
    return [{"state": r["state"],
             "questions": {QUESTION_ID: {**r["questions"][QUESTION_ID], "label": r["expected"][QUESTION_ID]}}}
            for r in jsonl_rows(frame)]


def write_jsonl(rows, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return path


def find_noul(response, question_id=QUESTION_ID) -> float:
    """P(yes) for `question_id` from a /v1/systemone JSON response, tolerant of the container name."""
    def walk(node, under):
        if isinstance(node, dict):
            if under and isinstance(node.get("noul"), (int, float)) and not isinstance(node.get("noul"), bool):
                return float(node["noul"])
            for key, value in node.items():
                found = walk(value, under or key == question_id)
                if found is not None:
                    return found
        elif isinstance(node, list):
            for value in node:
                found = walk(value, under)
                if found is not None:
                    return found
        return None

    value = walk(response, False)
    if value is None or not 0.0 <= value <= 1.0:
        raise ValueError(f"no probability for question {question_id!r} in response: {str(response)[:300]}")
    return value


def laya_arm(finetune: bool, work_dir, epochs: int = 4):
    def run(train, val, test):
        import laya

        def predict(frame):
            agent = laya.load(model_path)
            question = {QUESTION_ID: {"type": "noul", "instructions": QUESTION_TEXT}}
            try:
                return [float(agent.predict(text, question)["answers"][QUESTION_ID]["noul"]) for text in frame["text"]]
            finally:
                del agent
                gc.collect()
                with contextlib.suppress(Exception):
                    import torch
                    torch.cuda.empty_cache()

        model_path = LAYA_REPO
        if finetune:
            from huggingface_hub import snapshot_download
            from laya.train import TrainConfig, finetune as laya_finetune

            base = snapshot_download(LAYA_REPO)
            data = write_jsonl(jsonl_rows(train), Path(work_dir) / "laya_train.jsonl")
            out = Path(work_dir) / "laya_ft"
            laya_finetune(str(data), base, str(out), TrainConfig(epochs=epochs), device="auto")
            model_path = str(out)
        return predict(val), predict(test)

    return run


def free_port() -> int:
    """A port nothing is listening on right now, so a second server can never answer for the first."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _stop(process, grace: int = 30):
    """Stop `uv` and the python server it started (same process group), killing it if it will not exit."""
    if process.poll() is not None:
        return
    try:
        if hasattr(os, "killpg"):
            os.killpg(os.getpgid(process.pid), signal.SIGTERM)
        else:
            process.terminate()
        process.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        if hasattr(os, "killpg"):
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        else:
            process.kill()
        process.wait(timeout=grace)
    except ProcessLookupError:
        pass


def _tail(path, lines: int = 30) -> str:
    try:
        return "\n".join(Path(path).read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except OSError:
        return ""


@contextlib.contextmanager
def kev_server(kev_dir, run, port=None, wait_seconds: int = 1800, log_path=None):
    """Start `kev.serve` for a checkpoint on a free port and stop the whole process group afterwards."""
    port = port or free_port()
    log_path = Path(log_path or Path(kev_dir) / f"kev_serve_{port}.log")
    command = ["uv", "run", "--extra", "serve", "python", "-m", "kev.serve", "--run", str(run), "--port", str(port)]
    with open(log_path, "wb") as log:
        process = subprocess.Popen(command, cwd=str(kev_dir), stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            import requests

            deadline = time.time() + wait_seconds
            probe = {"state": "ready?", "model": "kev-latest",
                     "questions": {QUESTION_ID: {"type": "noul", "instructions": QUESTION_TEXT}}}
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f"kev.serve exited before it became ready. Last log lines:\n{_tail(log_path)}")
                try:
                    if requests.post(f"http://127.0.0.1:{port}/v1/systemone", json=probe, timeout=60).ok:
                        break
                except requests.RequestException:
                    pass
                if time.time() > deadline:
                    raise TimeoutError(f"kev.serve did not become ready. Last log lines:\n{_tail(log_path)}")
                time.sleep(10)
            yield f"http://127.0.0.1:{port}"
        finally:
            _stop(process)


def _kev_predict(url, frame):
    import requests

    out = []
    for text in frame["text"]:
        body = {"state": str(text), "model": "kev-latest",
                "questions": {QUESTION_ID: {"type": "noul", "instructions": QUESTION_TEXT}}}
        response = requests.post(f"{url}/v1/systemone", json=body, timeout=300)
        response.raise_for_status()
        out.append(find_noul(response.json()))
    return out


KEV_TRAIN_TIMEOUT = 4 * 3600


def kev_arm(finetune: bool, kev_dir, work_dir, epochs: int = 2, port=None):
    def run(train, val, test):
        checkpoint = KEV_REPO
        if finetune:
            data = write_jsonl(kev_jsonl_rows(train), Path(work_dir) / "kev_train.jsonl")
            out = Path(work_dir) / "kev_ft"
            subprocess.run(
                ["uv", "run", "python", "-m", "kev.train", "--data", str(data), "--base", KEV_BASE,
                 "--init_from", KEV_REPO, "--epochs", str(epochs), "--lr", "2e-5", "--batch", "1", "--accum", "8",
                 "--dtype", "bf16", "--checkpointing", "1", "--device", "cuda", "--out", str(out)],
                cwd=str(kev_dir), check=True, timeout=KEV_TRAIN_TIMEOUT)
            checkpoint = out
        with kev_server(kev_dir, checkpoint, port, log_path=Path(work_dir) / "kev_serve.log") as url:
            return _kev_predict(url, val), _kev_predict(url, test)

    return run
