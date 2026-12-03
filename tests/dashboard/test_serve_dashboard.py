import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts"))

import serve_dashboard  # noqa: E402
from bail_auditor.dashboard.active import publish_release  # noqa: E402
from test_active import stage  # noqa: E402


@pytest.fixture
def dist(tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html><title>x</title>", encoding="utf-8")
    publish_release(stage(tmp_path / "staging"), tmp_path / "data")
    return tmp_path


def test_serves_files_on_localhost_only_and_refuses_writes(dist):
    server = serve_dashboard.make_server(dist, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        assert host == "127.0.0.1"
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/data/active.json") as r:
            assert r.status == 200 and r.headers["Cache-Control"] == "no-store"      # the pointer moves between builds
            release_path = json.loads(r.read())["path"]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/data/{release_path}/bundle.json") as r:
            assert r.status == 200 and "immutable" in r.headers["Cache-Control"]    # a release folder never changes
        request = urllib.request.Request(f"http://127.0.0.1:{port}/data/active.json", data=b"{}", method="POST")
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(request)
        assert err.value.code == 405
    finally:
        server.shutdown()
        server.server_close()


def test_refuses_a_directory_that_is_not_a_built_dashboard(tmp_path, capsys):
    assert serve_dashboard.main(["--dist", str(tmp_path)]) == 2
    assert "REFUSED" in capsys.readouterr().err


def test_refuses_a_release_whose_files_no_longer_match_the_active_record(dist, capsys):
    folder = next((dist / "data" / "releases").iterdir())
    (folder / "bundle.json").write_bytes(b"{}")
    assert serve_dashboard.main(["--dist", str(dist)]) == 2
    assert "does not verify" in capsys.readouterr().err
