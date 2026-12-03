import io
import logging
import urllib.error

from bail_auditor.awsdata import pdfs


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _patch(monkeypatch, outcomes):
    calls = []

    def fake_urlopen(url, timeout):
        calls.append(url)
        outcome = outcomes[min(len(calls), len(outcomes)) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return _Response(outcome)

    monkeypatch.setattr(pdfs.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(pdfs.time, "sleep", lambda s: None)
    return calls


def test_a_transient_failure_is_retried_and_the_file_lands(monkeypatch, tmp_path):
    calls = _patch(monkeypatch, [TimeoutError("slow"), b"%PDF-ok"])
    target = tmp_path / "a.pdf"
    assert pdfs.download_pdf("data/pdf/x.pdf", target) == target
    assert target.read_bytes() == b"%PDF-ok" and len(calls) == 2
    assert not list(tmp_path.glob("*.part"))


def test_gives_up_after_the_tries_logs_it_and_leaves_nothing_behind(monkeypatch, tmp_path, caplog):
    calls = _patch(monkeypatch, [TimeoutError("slow")])
    target = tmp_path / "b.pdf"
    with caplog.at_level(logging.WARNING):
        pdfs.download_pdf("data/pdf/y.pdf", target, tries=3)
    assert not target.exists() and not list(tmp_path.glob("*.part")) and len(calls) == 3
    assert "data/pdf/y.pdf" in caplog.text


def test_a_missing_file_is_not_retried(monkeypatch, tmp_path):
    err = urllib.error.HTTPError("u", 404, "Not Found", {}, None)
    calls = _patch(monkeypatch, [err])
    pdfs.download_pdf("data/pdf/z.pdf", tmp_path / "c.pdf", tries=3)
    assert len(calls) == 1 and not (tmp_path / "c.pdf").exists()


def test_an_existing_file_is_left_alone(monkeypatch, tmp_path):
    calls = _patch(monkeypatch, [b"new"])
    target = tmp_path / "d.pdf"
    target.write_bytes(b"old")
    pdfs.download_pdf("data/pdf/w.pdf", target)
    assert target.read_bytes() == b"old" and calls == []
