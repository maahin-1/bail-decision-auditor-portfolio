"""The public, aggregate-only dashboard snapshot: derived from a verified local release by an explicit transformation, checked against a
committed key-path schema and content rules, installed without private files, and free of per-record material.

Most tests build a SYNTHETIC local release (invented data with a planted sentinel in the case text) and derive a snapshot from it; the last
group checks the COMMITTED snapshot itself, which a public clone has and a private research tree also has."""
import copy
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from bail_auditor.dashboard import bundle as B
from bail_auditor.dashboard import experiments as E
from bail_auditor.dashboard import public_snapshot as P
from bail_auditor.dashboard.active import load_active_json, publish_release, read_active

ROOT = Path(__file__).resolve().parents[2]
COMMITTED = ROOT / "public_snapshot" / "data"


@pytest.fixture
def local_release(inputs, tmp_path):
    """A synthetic local research release: lookup with one entry per record, record references under regions and findings."""
    bundle = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"], release={"profile": "partial", "omitted": ["synthetic"], "sources": {}})
    data = tmp_path / "local" / "data"
    staging = tmp_path / "local" / "staging"
    B.write_bundle(bundle, staging)
    publish_release(staging, data)
    return {"data": data, "bundle": bundle}


@pytest.fixture
def snapshot(local_release, tmp_path):
    out = tmp_path / "public" / "data"
    report = P.build_public_snapshot(local_release["data"], out, tmp_path / "public" / "staging")
    return {"out": out, "report": report, "source": local_release}


def _bundle_text(data_dir) -> str:
    active = read_active(data_dir)
    return (Path(data_dir) / active["path"] / "bundle.json").read_text(encoding="utf-8")


# ---- what the derivation does ---------------------------------------------------------------------------------------------------------

def test_the_synthetic_source_really_holds_per_record_material(local_release):
    """Guard: the tests below only mean something if the source has what the snapshot must lose."""
    b = local_release["bundle"]
    assert len(b["lookup"]["cases"]) > 50 and all(isinstance(c["id"], str) and c["id"] for c in b["lookup"]["cases"])
    referenced = [c for v in b["regions"]["tested"] + b["findings"]["flagged"] for c in (v.get("cases") or [])]
    assert referenced and all("case_id" in c for c in referenced)


def test_the_snapshot_drops_the_lookup_and_the_record_references_and_keeps_the_aggregates(snapshot):
    public = json.loads(_bundle_text(snapshot["out"]))
    source = snapshot["source"]["bundle"]
    assert public["lookup"] is None and public["orders"] is None
    assert not any("cases" in v for v in public["regions"]["tested"] + public["findings"]["flagged"])
    assert snapshot["report"]["record_references_removed"] > 0
    for section in ("overview", "reliability", "regions", "groups", "external", "method"):
        assert public[section] is not None
    assert [r["name"] for r in public["regions"]["tested"]] == [r["name"] for r in source["regions"]["tested"]]
    assert [r["n"] for r in public["regions"]["tested"]] == [r["n"] for r in source["regions"]["tested"]]      # counts and rates stay
    assert public["overview"]["total"] == source["overview"]["total"]


def test_no_record_id_case_text_or_lookup_entry_reaches_the_public_files(snapshot):
    text = _bundle_text(snapshot["out"]) + (Path(snapshot["out"]) / read_active(snapshot["out"])["path"] / "manifest.json").read_text(encoding="utf-8")
    source = snapshot["source"]["bundle"]
    assert "SECRETFACT" not in text
    assert not re.search(r"(?i)\b(bail1200|ildc|awshc)_", text)
    for case in source["lookup"]["cases"][:50]:
        assert f'"{case["id"]}"' not in text
    for forbidden in ('"case_id"', '"cases":', '"idx"', "http://", "https://", "orders.json"):
        assert forbidden not in text, forbidden
    assert "orders" not in read_active(snapshot["out"])["files"]


def test_the_snapshot_keeps_the_analysis_identity_and_has_its_own(snapshot):
    public = json.loads(_bundle_text(snapshot["out"]))
    source = snapshot["source"]["bundle"]
    ps = public["meta"]["public_snapshot"]
    assert public["meta"]["release"]["id"] == source["meta"]["release"]["id"]                  # the measured analysis is the same analysis
    assert public["meta"]["release"]["profile"] == "public" and set(P.OMITTED) <= set(public["meta"]["release"]["omitted"]) and len(P.OMITTED) == 2
    assert ps["snapshot_id"] == P.snapshot_id(public) and len(ps["snapshot_id"]) == 16
    manifest = load_active_json(snapshot["out"], "manifest")
    assert ps["derived_from"]["build_id"] != manifest["build_id"]                                # the snapshot is a different build
    assert snapshot["report"]["derived_from_build_id"] == ps["derived_from"]["build_id"]
    assert "illustration sentences" in ps["measured_on_real_data"] and "Nothing here is synthetic" not in ps["measured_on_real_data"]
    assert ps["derived_from"]["release_id"] == public["meta"]["release"]["id"] and ps["kept"] == sorted(k for k, v in public.items() if k != "meta" and v is not None)


def test_a_snapshot_is_refused_when_its_source_release_does_not_verify(local_release, tmp_path):
    active = read_active(local_release["data"])
    victim = Path(local_release["data"]) / active["path"] / "bundle.json"
    victim.write_bytes(victim.read_bytes() + b" ")
    with pytest.raises(P.SnapshotError, match="does not verify"):
        P.build_public_snapshot(local_release["data"], tmp_path / "out", tmp_path / "stg")
    assert not (tmp_path / "out" / "active.json").exists()


# ---- the checks refuse what must not be public ----------------------------------------------------------------------------------------

@pytest.fixture
def public_bundle(snapshot):
    return json.loads(_bundle_text(snapshot["out"]))


def _refix(bundle):
    """Recompute the snapshot id after an edit, so a test can reach the other checks instead of stopping at the identity check."""
    try:
        bundle["meta"]["public_snapshot"]["snapshot_id"] = P.snapshot_id(bundle)
    except ValueError:                                           # a non-finite number cannot be hashed; the check reports it instead
        pass
    return bundle


@pytest.mark.parametrize("edit, expect", [
    (lambda b: b["overview"].update(extra_field=1), "not on the key-path schema"),
    (lambda b: b["regions"]["tested"][0].update(cases=[]), "forbidden key"),
    (lambda b: b["regions"]["tested"][0].update(case_id="x"), "forbidden key"),
    (lambda b: b["regions"]["tested"][0].update(link="x"), "forbidden key"),
    (lambda b: b["overview"].update(headline="see bail1200_390 for the order"), "record id"),
    (lambda b: b["overview"].update(headline="see ILDC_1951_15"), "record id"),
    (lambda b: b["overview"].update(headline="KLHC01-001234-2020 was decided"), "case number"),
    (lambda b: b["overview"].update(headline="read https://example.org/order.pdf"), "contains a link"),
    (lambda b: b["overview"].update(headline="see www.example.org"), "contains a link"),
    (lambda b: b["overview"].update(headline="stored at C:\\Users\\someone\\data.csv"), "machine path"),
    (lambda b: b["overview"].update(headline="stored at /home/someone/data.csv"), "machine path"),
    (lambda b: b["overview"].update(headline="write to someone@example.org"), "e-mail"),
    (lambda b: b["overview"].update(headline="word " * 200), "could be source text"),
    (lambda b: b["overview"].update(headline="a court will predict the result"), "forbidden phrase"),
    (lambda b: b["regions"].update(chart=[{"name": "x"}] * 3000), "a list of 3000 items"),
    (lambda b: b["reliability"].update(scorecard=[0.5] * 1200), "a list of 1200 items"),                      # a number per record is refused
    (lambda b: b["meta"]["sources"].update({"https://host.example/order.pdf": "abc"}), "a key that contains a link"),
    (lambda b: b["meta"]["sources"].update({"C:/Users/someone/court_tests.csv": "abc"}), "a key that looks like a machine path"),
    (lambda b: b["meta"]["sources"].update({"someone@example.org": "abc"}), "a key that contains an e-mail"),
    (lambda b: b["meta"]["public_snapshot"]["derived_from"].update(release_id="0000000000000000"), "differs from /meta/release/id"),
    (lambda b: b["meta"]["public_snapshot"].update(kept=["overview"]), "does not match the sections"),
    (lambda b: b["overview"].update(n_robust=float("nan")), "non-finite"),
    (lambda b: b.update(lookup={"cases": []}), "must be removed"),
    (lambda b: b.update(orders={"n": 1}), "must be removed"),
    (lambda b: b["meta"]["release"].update(profile="current"), "must be 'public'"),
    (lambda b: b["meta"]["sources"].update({"bail1200_12": "abc"}), "does not look like a label"),
    (lambda b: b["meta"]["sources"].update({"a sentence that is not a label because it is far too long " * 5: "abc"}), "does not look like a label"),
])
def test_the_snapshot_checks_refuse_what_must_not_be_public(public_bundle, edit, expect):
    bad = copy.deepcopy(public_bundle)
    edit(bad)
    problems = P.snapshot_problems(_refix(bad))
    assert any(expect in p for p in problems), problems


def test_a_snapshot_edited_after_it_was_made_fails_its_identity_check(public_bundle):
    bad = copy.deepcopy(public_bundle)
    bad["overview"]["total"] = "9999"                            # a number changed, identity not recomputed
    assert any("snapshot_id" in p for p in P.snapshot_problems(bad))
    assert P.snapshot_problems(public_bundle) == []


def test_a_data_dependent_key_is_allowed_only_at_a_named_position(public_bundle):
    bad = copy.deepcopy(public_bundle)
    bad["overview"]["a court name"] = 1                           # a label-like key in a position that has fixed field names
    assert any("not on the key-path schema" in p for p in P.snapshot_problems(_refix(bad)))


def test_a_public_release_with_an_orders_file_is_refused(snapshot, tmp_path, public_bundle):
    out = tmp_path / "with_orders"
    shutil.copytree(snapshot["out"], out)
    active = read_active(out)
    release = out / active["path"]
    (release / "orders.json").write_text(json.dumps({"release_id": active["release_id"], "rows": []}), encoding="utf-8")
    import hashlib
    data = (release / "orders.json").read_bytes()
    active["files"]["orders"] = {"path": "orders.json", "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    (out / "active.json").write_text(json.dumps(active), encoding="utf-8")
    assert any("must not carry an orders file" in p for p in P.verify_public_release(out))


def _copy(snapshot, tmp_path, name):
    out = tmp_path / name
    shutil.copytree(snapshot["out"], out)
    return out


def test_a_public_folder_with_an_extra_release_or_file_or_top_level_item_is_refused(snapshot, tmp_path):
    assert P.verify_public_release(snapshot["out"]) == []
    old = _copy(snapshot, tmp_path, "old_release")
    (old / "releases" / "an-older-release").mkdir()
    assert any("other than the active one" in p for p in P.verify_public_release(old))
    extra = _copy(snapshot, tmp_path, "extra_file")
    (extra / read_active(extra)["path"] / "orders_backup.json").write_text("{}", encoding="utf-8")
    assert any("exactly the listed files" in p for p in P.verify_public_release(extra))
    top = _copy(snapshot, tmp_path, "top_item")
    (top / "notes.txt").write_text("x", encoding="utf-8")
    assert any("only active.json and releases" in p for p in P.verify_public_release(top))


def test_the_manifest_gets_the_content_checks_too(snapshot, tmp_path):
    out = _copy(snapshot, tmp_path, "bad_manifest")
    active = read_active(out)
    path = out / active["path"] / "manifest.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["sources"] = {**doc.get("sources", {}), "x": "read C:\\Users\\someone\\private.csv"}
    data = json.dumps(doc, indent=1).encode("utf-8")
    path.write_bytes(data)
    import hashlib
    active["files"]["manifest"].update(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
    (out / "active.json").write_text(json.dumps(active), encoding="utf-8")
    assert any(p.startswith("/manifest") and "machine path" in p for p in P.verify_public_release(out))


def test_building_a_new_snapshot_removes_the_older_release_from_the_public_folder(snapshot, local_release, tmp_path):
    again = P.build_public_snapshot(local_release["data"], snapshot["out"], tmp_path / "again_staging")
    assert sorted(p.name for p in (snapshot["out"] / "releases").iterdir()) == [Path(again["active"]).name]
    assert P.verify_public_release(snapshot["out"]) == []


# ---- installing the committed snapshot without private files -----------------------------------------------------------------------

def _install(args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "install_public_snapshot.py"), *args], capture_output=True, text=True, cwd=ROOT)


def test_the_installer_verifies_copies_and_refuses_to_replace_a_different_active_release(snapshot, tmp_path):
    target = tmp_path / "target"
    done = _install(["--source", str(snapshot["out"]), "--target", str(target)])
    assert done.returncode == 0, done.stderr
    assert P.verify_public_release(target) == [] and read_active(target)["path"] == read_active(snapshot["out"])["path"]
    # a different active release is already there: refuse, unless forced
    other = tmp_path / "other"
    (other / "releases").mkdir(parents=True)
    (other / "active.json").write_text(json.dumps({"path": "releases/some-other-release"}), encoding="utf-8")
    refused = _install(["--source", str(snapshot["out"]), "--target", str(other)])
    assert refused.returncode == 2 and "different active release" in refused.stderr
    assert json.loads((other / "active.json").read_text(encoding="utf-8"))["path"] == "releases/some-other-release"
    assert _install(["--source", str(snapshot["out"]), "--target", str(other), "--force"]).returncode == 0


def test_the_installer_refuses_a_snapshot_that_does_not_verify(snapshot, tmp_path):
    broken = tmp_path / "broken"
    shutil.copytree(snapshot["out"], broken)
    victim = broken / read_active(broken)["path"] / "bundle.json"
    victim.write_bytes(victim.read_bytes() + b" ")
    done = _install(["--source", str(broken), "--target", str(tmp_path / "t")])
    assert done.returncode == 2 and "does not verify" in done.stderr and not (tmp_path / "t" / "active.json").exists()


def _installer_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("install_public_snapshot_under_test", ROOT / "scripts" / "install_public_snapshot.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _damage_the_placed_release(monkeypatch, module):
    """Corrupt one byte of the release folder the installer has just put at its final location: the bytes that would be activated."""
    original = module._place_release

    def place_then_damage(staged, final):
        original(staged, final)
        victim = final / "bundle.json"
        victim.write_bytes(victim.read_bytes() + b" ")
    monkeypatch.setattr(module, "_place_release", place_then_damage)


def test_a_clean_install_activates_exactly_the_verified_bytes(snapshot, tmp_path):
    module = _installer_module()
    target = tmp_path / "target"
    assert module.main(["--source", str(snapshot["out"]), "--target", str(target)]) == 0
    release = read_active(snapshot["out"])["path"]
    for name in ("bundle.json", "manifest.json"):
        assert (target / release / name).read_bytes() == (snapshot["out"] / release / name).read_bytes()
    assert (target / "active.json").read_bytes() == (snapshot["out"] / "active.json").read_bytes()
    assert P.verify_public_release(target) == []
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".snapshot-staging-")]     # no staging folder or partial pointer is left behind
    assert not (target / "active.json.part").exists()


def _refuse_directory_renames(monkeypatch, module, times):
    """Make the first `times` renames of a folder fail the way Windows does for a folder another process still holds."""
    real = module.os.replace
    left = {"n": times}

    def flaky(src, dst):
        if Path(src).is_dir() and left["n"] > 0:
            left["n"] -= 1
            raise PermissionError(5, "Access is denied")
        return real(src, dst)
    monkeypatch.setattr(module.os, "replace", flaky)
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    return left


def test_a_refused_folder_rename_is_retried_and_the_install_still_succeeds(snapshot, tmp_path, monkeypatch):
    module = _installer_module()
    left = _refuse_directory_renames(monkeypatch, module, times=2)
    target = tmp_path / "retried"
    assert module.main(["--source", str(snapshot["out"]), "--target", str(target)]) == 0
    assert left["n"] == 0 and P.verify_public_release(target) == []


def test_when_every_rename_is_refused_the_copy_that_is_placed_is_checked_before_activation(snapshot, tmp_path, monkeypatch, capsys):
    module = _installer_module()
    _refuse_directory_renames(monkeypatch, module, times=10_000)
    ok = tmp_path / "copied"
    assert module.main(["--source", str(snapshot["out"]), "--target", str(ok)]) == 0 and P.verify_public_release(ok) == []
    # ... and a copy damaged on the way is refused, with no pointer written
    real_copytree = module.shutil.copytree
    bad = tmp_path / "copied_bad"

    def copy_then_damage(src, dst, *args, **kwargs):
        made = real_copytree(src, dst, *args, **kwargs)
        if Path(dst).parent == bad / "releases":                # only the copy made into the target, not the staging copy
            victim = Path(dst) / "manifest.json"
            victim.write_bytes(victim.read_bytes() + b" ")
        return made
    monkeypatch.setattr(module.shutil, "copytree", copy_then_damage)
    assert module.main(["--source", str(snapshot["out"]), "--target", str(bad)]) == 2
    assert "does not match the snapshot's pointer" in capsys.readouterr().err
    assert not (bad / "active.json").exists() and not any((bad / "releases").iterdir())


def test_a_rename_across_volumes_falls_back_to_a_checked_copy_and_an_unwritable_parent_falls_back_to_the_temp_folder(snapshot, tmp_path, monkeypatch):
    import errno
    module = _installer_module()
    real_replace, real_mkdtemp = module.os.replace, module.tempfile.mkdtemp

    def cross_volume(src, dst):
        if Path(src).is_dir():
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real_replace(src, dst)

    def unwritable_parent(*args, **kwargs):
        if kwargs.get("dir"):
            raise PermissionError(13, "Permission denied")
        return real_mkdtemp(*args, **kwargs)
    monkeypatch.setattr(module.os, "replace", cross_volume)
    monkeypatch.setattr(module.tempfile, "mkdtemp", unwritable_parent)
    target = tmp_path / "other_volume"
    assert module.main(["--source", str(snapshot["out"]), "--target", str(target)]) == 0
    assert P.verify_public_release(target) == []


def test_a_release_folder_that_appears_during_placement_is_left_alone(snapshot, tmp_path, monkeypatch, capsys):
    module = _installer_module()
    target = tmp_path / "target"
    release = read_active(snapshot["out"])["path"]

    def another_installer_got_there_first(staged, final):
        final.mkdir(parents=True)
        (final / "bundle.json").write_bytes(b"belongs to the other run")
        raise FileExistsError(str(final))
    monkeypatch.setattr(module, "_place_release", another_installer_got_there_first)
    assert module.main(["--source", str(snapshot["out"]), "--target", str(target)]) == 2
    assert "appeared while the installer was running" in capsys.readouterr().err
    assert (target / release / "bundle.json").read_bytes() == b"belongs to the other run" and not (target / "active.json").exists()


def test_an_existing_path_that_is_not_a_release_folder_is_refused_without_a_traceback(snapshot, tmp_path, capsys):
    module = _installer_module()
    target = tmp_path / "target"
    release = read_active(snapshot["out"])["path"]
    (target / "releases").mkdir(parents=True)
    (target / release).write_bytes(b"a file where a release folder should be")
    assert module.main(["--source", str(snapshot["out"]), "--target", str(target)]) == 2
    assert "never rewritten" in capsys.readouterr().err
    assert (target / release).read_bytes() == b"a file where a release folder should be" and not (target / "active.json").exists()


def test_a_pointer_that_cannot_be_replaced_leaves_the_previous_pointer_and_removes_only_the_folder_this_run_placed(snapshot, tmp_path, monkeypatch, capsys):
    module = _installer_module()
    target = tmp_path / "target"
    previous = target / "releases" / "some-other-release"
    previous.mkdir(parents=True)
    (previous / "bundle.json").write_bytes(b'{"kept": true}')
    pointer = json.dumps({"path": "releases/some-other-release"})
    (target / "active.json").write_text(pointer, encoding="utf-8")
    real = module.os.replace

    def pointer_is_held_open(src, dst):
        if Path(dst).name == "active.json":
            raise PermissionError(5, "Access is denied")
        return real(src, dst)
    monkeypatch.setattr(module.os, "replace", pointer_is_held_open)
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    assert module.main(["--source", str(snapshot["out"]), "--target", str(target), "--force"]) == 2
    assert "could not be replaced" in capsys.readouterr().err
    assert (target / "active.json").read_text(encoding="utf-8") == pointer and (previous / "bundle.json").read_bytes() == b'{"kept": true}'
    assert not (target / read_active(snapshot["out"])["path"]).exists() and not (target / "active.json.part").exists()


def test_damage_to_the_copy_that_would_be_activated_is_refused_on_a_fresh_target(snapshot, tmp_path, monkeypatch, capsys):
    module = _installer_module()
    _damage_the_placed_release(monkeypatch, module)
    target = tmp_path / "fresh"
    assert module.main(["--source", str(snapshot["out"]), "--target", str(target)]) == 2
    assert "does not match the snapshot's pointer" in capsys.readouterr().err
    assert not (target / "active.json").exists() and not (target / "active.json.part").exists()
    assert not any((target / "releases").iterdir())                           # the damaged folder was removed, not left to be picked up later
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".snapshot-staging-")]


def test_damage_to_the_activated_copy_keeps_the_previous_active_pointer_and_its_release(snapshot, tmp_path, monkeypatch, capsys):
    module = _installer_module()
    target = tmp_path / "target"
    previous = target / "releases" / "some-other-release"
    previous.mkdir(parents=True)
    (previous / "bundle.json").write_bytes(b'{"kept": true}')
    pointer = json.dumps({"path": "releases/some-other-release"})
    (target / "active.json").write_text(pointer, encoding="utf-8")
    _damage_the_placed_release(monkeypatch, module)
    assert module.main(["--source", str(snapshot["out"]), "--target", str(target), "--force"]) == 2
    assert "does not match the snapshot's pointer" in capsys.readouterr().err
    assert (target / "active.json").read_text(encoding="utf-8") == pointer
    assert (previous / "bundle.json").read_bytes() == b'{"kept": true}'
    assert not (target / read_active(snapshot["out"])["path"]).exists()


def test_an_existing_release_folder_is_never_rewritten_and_a_damaged_one_is_refused(snapshot, tmp_path, capsys):
    module = _installer_module()
    target = tmp_path / "target"
    assert module.main(["--source", str(snapshot["out"]), "--target", str(target)]) == 0
    release = read_active(snapshot["out"])["path"]
    installed = (target / release / "bundle.json")
    clean = installed.read_bytes()
    assert module.main(["--source", str(snapshot["out"]), "--target", str(target)]) == 0     # the same release again changes nothing
    assert installed.read_bytes() == clean
    damaged = clean + b" "
    installed.write_bytes(damaged)
    pointer = (target / "active.json").read_bytes()
    capsys.readouterr()
    assert module.main(["--source", str(snapshot["out"]), "--target", str(target), "--force"]) == 2
    assert "never rewritten" in capsys.readouterr().err
    assert installed.read_bytes() == damaged and (target / "active.json").read_bytes() == pointer


# ---- the committed snapshot itself -------------------------------------------------------------------------------------------------------

def test_the_committed_snapshot_verifies_and_carries_no_per_record_material():
    assert P.verify_public_release(COMMITTED) == []
    text = _bundle_text(COMMITTED)
    assert not re.search(r"(?i)\b(bail1200|ildc|awshc)_", text) and '"case_id"' not in text and "https://" not in text
    bundle = json.loads(text)
    assert bundle["lookup"] is None and bundle["orders"] is None and bundle["meta"]["release"]["profile"] == "public"
    assert bundle["meta"]["public_snapshot"]["snapshot_id"] == P.snapshot_id(bundle)


def test_the_committed_snapshot_carries_the_experiments_summary_that_passes_the_exporters_own_checks():
    exp = json.loads(_bundle_text(COMMITTED))["experiments"]
    assert E.public_problems(exp) == [] and exp["identity"]["experiments_id"] == E.experiments_id(exp)
    assert exp["benchmark"]["design"]["n_splits"] == 5 and len(exp["benchmark"]["models"]) == 3
    # the historical sources it names are documents a public clone has
    for run in exp["historical"]:
        for fig in run["figures"]:
            if fig["kind"] == "documented summary":
                assert (ROOT / fig["source"]).is_file(), fig["source"]


def test_the_committed_schema_matches_the_committed_snapshot():
    bundle = json.loads(_bundle_text(COMMITTED))
    schema = P.load_schema()
    assert P.key_paths(bundle, "", tuple(schema["dynamic"])) <= schema["paths"]
    assert sorted(schema["dynamic"]) == sorted(P.DYNAMIC_POSITIONS)
