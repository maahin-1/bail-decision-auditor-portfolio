from pathlib import Path

import pytest

from bail_auditor.awsdata.fetch import fetch_year, local_name
from bail_auditor.awsdata.listing import list_keys

NS = "http://s3.amazonaws.com/doc/2006-03-01/"


def _page(keys, token=None):
    items = "".join(f"<Contents><Key>{k}</Key><Size>{s}</Size></Contents>" for k, s in keys)
    tail = f"<IsTruncated>true</IsTruncated><NextContinuationToken>{token}</NextContinuationToken>" if token else "<IsTruncated>false</IsTruncated>"
    return f'<ListBucketResult xmlns="{NS}">{items}{tail}</ListBucketResult>'.encode()


KEY_A = "metadata/parquet/year=2023/court=11_24/bench=sikkimhc_pg/metadata.parquet"
KEY_B = "metadata/parquet/year=2023/court=14_25/bench=manipurhc_pg/metadata.parquet"


def test_list_keys_follows_continuation_token():
    seen = []

    def get(url):
        seen.append(url)
        return _page([(KEY_A, 5)], token="tok1") if "continuation-token" not in url else _page([(KEY_B, 7)])

    assert list_keys("metadata/parquet/year=2023/", base_url="http://x", get=get) == [(KEY_A, 5), (KEY_B, 7)]
    assert "continuation-token=tok1" in seen[1]
    assert "prefix=metadata%2Fparquet%2Fyear%3D2023%2F" in seen[0]


def test_local_name_is_flat_and_keeps_court_and_bench():
    assert local_name(KEY_A) == "year=2023__court=11_24__bench=sikkimhc_pg__metadata.parquet"


def _fake_download(payloads):
    calls = []

    def download(url, path):
        calls.append(url)
        key = next(k for k in payloads if k.split("/")[3].split("=")[1] in url and k.split("/")[4].split("=")[1] in url)
        Path(path).write_bytes(payloads[key])

    return download, calls


def test_fetch_skips_complete_file_and_redownloads_short_one(tmp_path):
    listing = [(KEY_A, 5), (KEY_B, 7)]
    (tmp_path / local_name(KEY_A)).write_bytes(b"12345")      # complete
    (tmp_path / local_name(KEY_B)).write_bytes(b"123")        # short
    download, calls = _fake_download({KEY_A: b"12345", KEY_B: b"1234567"})
    out = fetch_year(2023, tmp_path, base_url="http://x", lister=lambda *a, **k: listing, download=download)
    assert len(calls) == 1 and "manipurhc_pg" in calls[0]
    assert sorted(p.name for p in out) == sorted([local_name(KEY_A), local_name(KEY_B)])
    assert (tmp_path / local_name(KEY_B)).read_bytes() == b"1234567"


def test_failed_or_wrong_size_download_leaves_no_file(tmp_path):
    def bad(url, path):
        Path(path).write_bytes(b"12")                         # wrong size (listing says 5)

    with pytest.raises(IOError):
        fetch_year(2023, tmp_path, base_url="http://x", lister=lambda *a, **k: [(KEY_A, 5)], download=bad)
    assert list(tmp_path.iterdir()) == []

    def boom(url, path):
        Path(path).write_bytes(b"1")
        raise ConnectionError("cut")

    with pytest.raises(ConnectionError):
        fetch_year(2023, tmp_path, base_url="http://x", lister=lambda *a, **k: [(KEY_A, 5)], download=boom)
    assert list(tmp_path.iterdir()) == []
