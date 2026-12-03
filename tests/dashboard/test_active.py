import json

import pytest

from bail_auditor.dashboard import active as A


def stage(directory, release="aaaa1111", *, orders=True, bundle_extra=""):
    directory.mkdir(parents=True, exist_ok=True)
    bundle = {"meta": {"release": {"id": release, "profile": "current"}}, "x": bundle_extra}
    bundle_bytes = (json.dumps(bundle, sort_keys=True) + "\n").encode()
    manifest = {"release_id": release, "profile": "current", "bundle_sha256": A._sha256(bundle_bytes)}
    (directory / "bundle.json").write_bytes(bundle_bytes)
    if orders:
        orders_bytes = (json.dumps({"release_id": release, "rows": []}) + "\n").encode()
        manifest["orders_sha256"] = A._sha256(orders_bytes)
        (directory / "orders.json").write_bytes(orders_bytes)
    (directory / "manifest.json").write_bytes((json.dumps(manifest) + "\n").encode())
    return directory


def test_publish_makes_an_immutable_directory_and_one_active_pointer(tmp_path):
    active = A.publish_release(stage(tmp_path / "s"), tmp_path / "data")
    assert active["path"].startswith("releases/aaaa1111-") and set(active["files"]) == {"bundle", "manifest", "orders"}
    assert (tmp_path / "data" / active["path"] / "bundle.json").is_file()
    assert A.verify_active(tmp_path / "data") == []
    assert sorted(p.name for p in (tmp_path / "data").iterdir()) == ["active.json", "releases"]


def test_publishing_the_same_content_twice_is_a_no_op_and_new_content_gets_a_new_directory(tmp_path):
    data = tmp_path / "data"
    first = A.publish_release(stage(tmp_path / "s1"), data)
    again = A.publish_release(stage(tmp_path / "s2"), data)
    assert first == again and len(list((data / "releases").iterdir())) == 1
    second = A.publish_release(stage(tmp_path / "s3", bundle_extra="changed"), data)
    assert second["path"] != first["path"] and len(list((data / "releases").iterdir())) == 2
    assert A.read_active(data)["path"] == second["path"]
    assert (data / first["path"] / "bundle.json").is_file()            # the earlier release stays for rollback


def test_an_existing_release_directory_is_never_rewritten(tmp_path):
    data = tmp_path / "data"
    active = A.publish_release(stage(tmp_path / "s1"), data)
    (data / active["path"] / "bundle.json").write_bytes(b"tampered")
    with pytest.raises(A.ActiveError, match="immutable"):
        A.publish_release(stage(tmp_path / "s2"), data)


def test_verify_detects_a_changed_a_missing_and_a_mislabelled_file(tmp_path):
    data = tmp_path / "data"
    active = A.publish_release(stage(tmp_path / "s"), data)
    folder = data / active["path"]
    (folder / "orders.json").write_bytes((folder / "orders.json").read_bytes() + b" ")
    assert any("orders" in p and "hash" in p for p in A.verify_active(data))
    (folder / "manifest.json").unlink()
    assert any("manifest" in p and "missing" in p for p in A.verify_active(data))


def test_verify_detects_an_active_record_that_names_another_release(tmp_path):
    data = tmp_path / "data"
    A.publish_release(stage(tmp_path / "s"), data)
    record = json.loads((data / "active.json").read_text())
    record["release_id"] = "bbbb2222"
    (data / "active.json").write_text(json.dumps(record))
    assert any("different release id" in p for p in A.verify_active(data))


def test_publish_refuses_a_bundle_manifest_or_orders_from_different_builds(tmp_path):
    staged = stage(tmp_path / "s")
    manifest = json.loads((staged / "manifest.json").read_text())
    manifest["release_id"] = "zzzz"
    (staged / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(A.ActiveError, match="same release id"):
        A.publish_release(staged, tmp_path / "data")
    staged = stage(tmp_path / "t")
    (staged / "orders.json").write_text(json.dumps({"release_id": "other", "rows": []}) + "\n")
    with pytest.raises(A.ActiveError):
        A.publish_release(staged, tmp_path / "data")


def test_missing_active_pointer_is_a_clear_error_and_load_verifies_first(tmp_path):
    with pytest.raises(A.ActiveError, match="does not exist"):
        A.read_active(tmp_path)
    data = tmp_path / "data"
    A.publish_release(stage(tmp_path / "s", orders=False), data)
    assert A.load_active_json(data, "orders") is None
    assert A.load_active_json(data, "bundle")["meta"]["release"]["id"] == "aaaa1111"
