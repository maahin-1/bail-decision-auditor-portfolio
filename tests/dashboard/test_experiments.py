"""The public experiments export: it must verify its evidence, carry only allowlisted aggregates, refuse mismatches, and join the dashboard
build without changing the analysis release id. SYNTHETIC evidence only: the benchmark runs on an invented table, and nothing here is a result."""
import copy
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from bail_auditor.dashboard import bundle as B
from bail_auditor.dashboard import experiments as E
from bail_auditor.modeling.devcv.artifacts import manifest_of, read_json, sha256_file, write_json
from bail_auditor.modeling.devcv.workflow import run_benchmark
from frames import build_target_status_table

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL_FILE = ROOT / "experiments" / "dev_cv_bail1200_v1" / "protocol.json"
LADDER = {"n": {"train": 5, "val": 1, "test": 2}, "test_grant_rate": 0.7, "models": {k: {"macro_f1": 0.5, "accuracy": 0.6, "brier": 0.2, "ece": 0.01}
                                                                                   for k in ("A_court_only", "B_structured", "C_text_plus_structured", "T_tail_control")}}


def _build(base: Path):
    table = base / "targets.csv"
    build_target_status_table(n_bail=110, n_ildc=9, repeated_pairs=3, conflicting_pairs=1).to_csv(table, index=False)
    raw = base / "raw.csv"
    pd.DataFrame({"case_id": range(110), "case_title": [f"Title {i // 2}" for i in range(110)], "accused_name": [f"Name {i // 3}" for i in range(110)]}).to_csv(raw, index=False)
    out = base / "artifacts" / "experiments"
    run_benchmark(PROTOCOL_FILE, table, out, repo_root=ROOT, raw_table_path=raw, allow_uncommitted_protocol=True, run_id="r1")
    run_dir = next((out / "dev_cv_bail1200_v1").iterdir())
    registry = out / "registry.json"
    reg = read_json(registry)
    reg["runs"][0]["path"] = str(run_dir)                                   # absolute: the synthetic run lives outside the repository
    write_json(registry, reg)
    (base / "art").mkdir()
    write_json(base / "art" / "result.json", {"m": 0.5})
    (base / "doc.md").write_text("The figure 0.674 was recorded in a summary.", encoding="utf-8")
    spec = base / "hist.json"
    write_json(spec, {"spec_version": "t", "rule": "r", "runs": [
        {"run_id": "kept", "group": "Kept group", "title": "t", "expected_artifacts": ["art/result.json"], "documents": [],
         "artifact_values": [{"artifact": "art/result.json", "key_path": "m", "meaning": "x"}], "figures": [{"label": "A saved value", "artifact_value": 0, "meaning": "x"}],
         "public_note": "n", "comparability": "not comparable with the development/CV benchmark"},
        {"run_id": "gone", "group": "Gone group", "title": "t", "expected_artifacts": ["art/gone.json"],
         "documents": [{"path": "doc.md", "quote": "The figure 0.674 was recorded"}], "figures": [{"label": "A summary value", "value": 0.674, "document": 0, "anchor": "The figure 0.674 was recorded"}],
         "public_note": "n", "comparability": "not comparable with the development/CV benchmark"}]})
    ladder = base / "ladder.json"
    write_json(ladder, LADDER)
    assessment = base / "assessment.json"
    write_json(assessment, {"assessment_version": 1})
    return {"base": base, "run_dir": run_dir, "registry": registry, "spec": spec, "ladder": ladder, "assessment": assessment, "table": table}


@pytest.fixture(scope="module")
def evidence(tmp_path_factory):
    return _build(tmp_path_factory.mktemp("exp_evidence"))


def export(ev, **over):
    args = dict(registry_path=ev["registry"], protocol_path=PROTOCOL_FILE, historical_spec=ev["spec"], ladder_path=ev["ladder"],
                ladder_assessment_path=ev["assessment"], repo_root=ev["base"], require_committed=False)
    args.update(over)
    return E.build_experiments(**args)


@pytest.fixture(scope="module")
def doc(evidence):
    return export(evidence)


@pytest.fixture
def copy_of(evidence, tmp_path):
    """A private copy of the run and registry, so a test may tamper with them."""
    target = tmp_path / "artifacts" / "experiments"
    shutil.copytree(evidence["run_dir"].parent.parent, target)
    run_dir = next((target / "dev_cv_bail1200_v1").iterdir())
    reg = read_json(target / "registry.json")
    reg["runs"][0]["path"] = str(run_dir)
    write_json(target / "registry.json", reg)
    return {**evidence, "run_dir": run_dir, "registry": target / "registry.json"}


# ---- the document -------------------------------------------------------------------------------------------------------------------

def test_the_export_carries_the_verified_run_with_its_identities(doc, evidence):
    manifest = read_json(evidence["run_dir"] / "run_manifest.json")
    ident = doc["identity"]
    assert ident["run_id"] == "r1" and ident["protocol_sha256"] == manifest["protocol"]["sha256"] and ident["frame_sha256"] == manifest["dataset"]["frame_sha256"]
    assert ident["folds_sha256"] == manifest["folds"]["sha256"] and ident["registry_anchor_matches"] is True
    assert ident["verified_at_export"] == {"bundle_integrity": True, "fold_pipelines_reloaded": 15, "final_pipeline_replayed": True, "pickles_loaded_only_after_integrity": True}
    assert ident["experiments_id"] == E.experiments_id(doc) and len(ident["experiments_id"]) == 16
    assert doc["benchmark"]["replay"]["fold_pipelines_checked"] == 15 and doc["benchmark"]["replay"]["final_kind"] == "in-sample engineering replay"


def test_exported_numbers_are_the_saved_ones_and_fold_means_are_kept_apart_from_combined_scores(doc, evidence):
    metrics = read_json(evidence["run_dir"] / "metrics.json")
    for model in doc["benchmark"]["models"]:
        saved = metrics["models"][model["id"]]
        assert model["mean_macro_f1"] == saved["aggregate"]["macro_f1"]["mean"] and model["pooled"]["macro_f1"] == saved["pooled"]["macro_f1"]
        assert model["fold_macro_f1"] == [f["macro_f1"] for f in saved["per_fold"]] and len(model["fold_macro_f1"]) == 5
        assert model["pooled"]["confusion"] == saved["pooled"]["confusion"]["matrix"]
        assert model["timing"]["mean_fit_seconds"] == saved["timing"]["mean_fit_seconds"]
    sel = doc["benchmark"]["selection"]
    assert sel["provisional"] is True and "superiority is not established" in sel["caveat"] and len(sel["per_fold_differences"]) == 5
    assert doc["benchmark"]["cohort"]["rows_admitted"] == 114 and doc["benchmark"]["cohort"]["excluded"][0]["n"] == 9


def test_historical_figures_come_only_from_surviving_artifacts_or_verified_quotes(doc):
    kept, gone = doc["historical"]
    assert kept["evidence_state"] == "artifact_available" and kept["figures"] == [{"label": "A saved value", "value": 0.5, "kind": "read from saved result file", "source": "art/result.json"}]
    assert gone["evidence_state"] == "historical_summary_only" and gone["figures"][0]["value"] == 0.674 and gone["original_artifacts_absent"] == ["art/gone.json"]
    assert gone["figures"][0]["kind"] == "documented summary"


def test_the_leakage_lab_describes_every_condition_the_ladder_has(doc):
    lab = doc["leakage_lab"]
    assert [c["key"] for c in lab["conditions"]] == list(LADDER["models"]) and lab["head_chars"] == 1500 and lab["tail_chars"] == 1500
    assert all(i["kind"] == "illustrative paraphrase" for i in lab["illustrations"]) and "not measured errors" in lab["illustrations_note"]


# ---- privacy -----------------------------------------------------------------------------------------------------------------------

def test_nothing_identifying_reaches_the_export(doc, evidence):
    text = json.dumps(doc)
    table = pd.read_csv(evidence["table"])
    for case_id in table["case_id"]:
        assert case_id not in text
    for summary in table["fact_summary"].head(40):
        assert summary[:25] not in text
    for fragment in (str(evidence["base"]), str(evidence["run_dir"]), "ildc_", "Accused number", "hostname", "processor"):
        assert fragment not in text, fragment
    assert E.public_problems(doc) == []
    assert max(len(s) for s in _strings(doc)) < E.MAX_STRING


def _strings(node):
    if isinstance(node, dict):
        for v in node.values():
            yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)
    elif isinstance(node, str):
        yield node


@pytest.mark.parametrize("edit, expect", [
    (lambda d: d["benchmark"].update(case_id="bail1200_5"), "forbidden key"),
    (lambda d: d["identity"].update(hostname="x"), "not on the allowlist"),
    (lambda d: d["benchmark"].update(extra_field=1), "not on the allowlist"),
    (lambda d: d["benchmark"]["limits"].append("see C:\\Users\\someone\\private\\file.csv"), "machine path"),
    (lambda d: d["benchmark"]["limits"].append("see /home/someone/private"), "machine path"),
    (lambda d: d["benchmark"]["limits"].append("the order bail1200_390 was mis-read"), "record id"),
    (lambda d: d["benchmark"]["limits"].append("ildc_1951_15 is quarantined"), "record id"),
    (lambda d: d["benchmark"]["limits"].append("x" * 800), "could be source text"),
    (lambda d: d["benchmark"]["limits"].append("a model will predict the result"), "forbidden phrase"),
    (lambda d: d["benchmark"]["models"][0].update(predictions=[1, 0]), "forbidden key"),
    (lambda d: d["benchmark"]["models"][0].update(text="a summary"), "forbidden key"),
    (lambda d: d["benchmark"]["models"][0]["pooled"].update(brier=float("nan")), "non-finite"),
    # the typed schema: nested keys, per-case lists, objects keyed by id, ids in other spellings, text that is not a sentence of ours
    (lambda d: d["benchmark"]["models"][0].update(oof_probabilities=[0.5] * 1200), "not on the allowlist"),
    (lambda d: d["benchmark"]["models"][0].update(errors=[{"id": "390", "summary": "x"}]), "not on the allowlist"),
    (lambda d: d["benchmark"]["models"][0]["reliability"][0].update(case_ids=[390]), "not on the allowlist"),
    (lambda d: d["historical"][0].update(accused_name="a name"), "not on the allowlist"),
    (lambda d: d["leakage_lab"]["conditions"][0].update(extra="x"), "not on the allowlist"),
    (lambda d: d["benchmark"]["design"]["folds"][0].update(members=[1, 2]), "not on the allowlist"),
    (lambda d: d["benchmark"]["models"][0]["fold_macro_f1"].extend([0.5] * 100), "a list of"),
    (lambda d: d["benchmark"]["limits"].extend(["x"] * 100), "a list of"),
    (lambda d: d["benchmark"]["models"][0]["pooled"].update(confusion={"390": [1, 2]}), "expected a list"),
    (lambda d: d["benchmark"]["models"][0].update(label={"390": 1}), "expected a single value"),
    (lambda d: d["benchmark"]["cohort"]["label_counts"].update({"390": 1}), "not on the allowlist"),
    (lambda d: d["benchmark"]["limits"].append("see BAIL1200_390"), "record id"),
    (lambda d: d["benchmark"]["limits"].append("see /mnt/c/private/file"), "machine path"),
    (lambda d: d["benchmark"]["limits"].append("a summary-sized text " + "word " * 60), "could be source text"),
    (lambda d: d["leakage_lab"]["illustrations"][0].update(failure="word " * 70), "could be source text"),
])
def test_the_public_check_catches_what_must_not_leave(doc, edit, expect):
    bad = copy.deepcopy(doc)
    edit(bad)
    problems = E.public_problems(bad)
    assert any(expect in p for p in problems), problems


# ---- mismatched or tampered evidence is refused ----------------------------------------------------------------------------------------

def test_a_tampered_metrics_file_is_refused_by_the_bundle_manifest(copy_of):
    path = copy_of["run_dir"] / "metrics.json"
    metrics = read_json(path)
    metrics["models"]["B_word_tfidf_lr"]["pooled"]["accuracy"] += 0.05
    write_json(path, metrics)
    with pytest.raises(E.ExperimentsError, match="does not match its manifest"):
        export(copy_of)


def test_a_rewritten_bundle_manifest_is_refused_by_the_registry_copy(copy_of):
    path = copy_of["run_dir"] / "metrics.json"
    metrics = read_json(path)
    metrics["models"]["B_word_tfidf_lr"]["pooled"]["accuracy"] += 0.05
    write_json(path, metrics)
    write_json(copy_of["run_dir"] / "bundle_manifest.json", {"run_id": "r1", "files": manifest_of(copy_of["run_dir"])})
    with pytest.raises(E.ExperimentsError, match="registry recorded"):
        export(copy_of)


def test_even_a_fully_rewritten_bundle_cannot_carry_numbers_the_saved_predictions_do_not_give(copy_of):
    path = copy_of["run_dir"] / "metrics.json"
    metrics = read_json(path)
    metrics["models"]["B_word_tfidf_lr"]["pooled"]["accuracy"] += 0.05
    write_json(path, metrics)
    manifest_file = copy_of["run_dir"] / "bundle_manifest.json"
    write_json(manifest_file, {"run_id": "r1", "files": manifest_of(copy_of["run_dir"])})
    reg = read_json(copy_of["registry"])
    reg["runs"][0]["bundle_manifest_sha256"] = sha256_file(manifest_file)           # the attacker also fixes the outside copy
    write_json(copy_of["registry"], reg)
    with pytest.raises(E.ExperimentsError, match="out-of-fold predictions give"):
        export(copy_of)


def _rewrite(ev, filename, mutate):
    """Change one file of the private bundle AND repair the bundle manifest and the registry's copy of its hash, as a determined editor would."""
    path = ev["run_dir"] / filename
    data = read_json(path)
    mutate(data)
    write_json(path, data)
    manifest_file = ev["run_dir"] / "bundle_manifest.json"
    write_json(manifest_file, {"run_id": "r1", "files": manifest_of(ev["run_dir"])})
    reg = read_json(ev["registry"])
    reg["runs"][0]["bundle_manifest_sha256"] = sha256_file(manifest_file)
    write_json(ev["registry"], reg)


def _first_occupied_bin(model):
    return next(b for b in model["pooled"]["reliability"] if b["n"])


@pytest.mark.parametrize("filename, mutate, match", [
    ("metrics.json", lambda m: m["models"]["B_word_tfidf_lr"]["aggregate"]["macro_f1"].update(mean=m["models"]["B_word_tfidf_lr"]["aggregate"]["macro_f1"]["mean"] + 0.01), "mean fold macro_f1"),
    ("metrics.json", lambda m: m["models"]["B_word_tfidf_lr"]["aggregate"]["macro_f1"].update(sd=0.5), "fold macro_f1 spread"),
    ("metrics.json", lambda m: m["models"]["B_word_tfidf_lr"]["aggregate"]["macro_f1"].update(max=0.99), "fold macro_f1 maximum"),
    ("metrics.json", lambda m: m["models"]["B_word_tfidf_lr"]["aggregate"]["accuracy"].update(mean=0.99), "mean fold accuracy"),
    ("metrics.json", lambda m: m["models"]["B_word_tfidf_lr"]["aggregate"]["brier"].update(mean=0.99), "mean fold brier"),
    ("metrics.json", lambda m: m["models"]["B_word_tfidf_lr"]["aggregate"]["log_loss"].update(mean=0.01), "mean fold log_loss"),
    ("metrics.json", lambda m: m["models"]["B_word_tfidf_lr"]["pooled"]["per_class"]["bail_denied"].update(recall=0.123), "pooled bail_denied recall"),
    ("metrics.json", lambda m: m["models"]["B_word_tfidf_lr"]["pooled"]["per_class"]["bail_granted"].update(support=1), "pooled bail_granted support"),
    ("metrics.json", lambda m: _first_occupied_bin(m["models"]["B_word_tfidf_lr"]).update(observed_granted_share=0.123), "observed granted"),
    ("metrics.json", lambda m: _first_occupied_bin(m["models"]["B_word_tfidf_lr"]).update(n=1), "reliability bin"),
    ("metrics.json", lambda m: m["models"]["B_word_tfidf_lr"]["per_fold"][0].update(constant_baseline_accuracy=0.01), "majority-class baseline"),
    ("metrics.json", lambda m: m["models"]["B_word_tfidf_lr"]["per_fold"].pop(), "do not cover every fold"),
    ("metrics.json", lambda m: m["models"]["B_word_tfidf_lr"]["pooled"].update(n=5), "pooled case count"),
    ("dataset_manifest.json", lambda d: d["label_counts"].update({"bail_granted(1)": d["label_counts"]["bail_granted(1)"] + 1}), "granted records"),
    ("dataset_manifest.json", lambda d: d["groups"].update(n_groups=d["groups"]["n_groups"] + 1), "groups"),
    ("fold_summary.json", lambda f: f["folds"][0].update(n_heldout=f["folds"][0]["n_heldout"] + 1), "held-out records"),
])
def test_a_consistently_rewritten_bundle_cannot_carry_aggregates_the_saved_predictions_do_not_give(copy_of, filename, mutate, match):
    _rewrite(copy_of, filename, mutate)
    with pytest.raises(E.ExperimentsError, match=match):
        export(copy_of)


def _drop_last_fold(f):
    f["folds"].pop()


def _add_fold(f):
    f["folds"].append({**f["folds"][0], "fold": 9})


def _repeat_fold(f):
    f["folds"].append(dict(f["folds"][0]))


@pytest.mark.parametrize("mutate, match", [
    (lambda f: f.update(n_splits=4), "number of folds disagrees: protocol 5, fold summary declares 4"),       # the declared count conflicts with the manifest
    (lambda f: f.update(n_splits=6), "number of folds disagrees"),
    (_repeat_fold, "more than once"),                                                                         # a duplicate summary fold id
    (_drop_last_fold, "different folds"),                                                                     # a summary fold id missing from the summary
    (_add_fold, "different folds"),                                                                           # an extra summary fold id
])
def test_the_declared_fold_count_and_fold_ids_must_agree_with_the_manifest_and_protocol(copy_of, mutate, match):
    _rewrite(copy_of, "fold_summary.json", mutate)
    with pytest.raises(E.ExperimentsError, match=match):
        export(copy_of)


def test_the_fold_contract_is_checked_against_the_protocol_and_the_manifest_directly():
    protocol = {"folds": {"n_splits": 5}}
    manifest = pd.DataFrame({"fold": [0, 1, 2, 3, 4] * 2})
    summary = {"n_splits": 5, "folds": [{"fold": i} for i in range(5)]}
    assert E._check_folds(protocol, summary, manifest) == 5
    with pytest.raises(E.ExperimentsError, match="protocol 4, fold summary declares 5"):                 # the protocol says four
        E._check_folds({"folds": {"n_splits": 4}}, summary, manifest)
    with pytest.raises(E.ExperimentsError, match="number their folds|number its folds"):                  # the manifest skips a number
        E._check_folds(protocol, {"n_splits": 5, "folds": [{"fold": i} for i in (0, 1, 2, 3, 5)]}, pd.DataFrame({"fold": [0, 1, 2, 3, 5]}))
    with pytest.raises(E.ExperimentsError, match="different folds"):                                         # the manifest has only four folds
        E._check_folds(protocol, summary, pd.DataFrame({"fold": [0, 1, 2, 3]}))
    for bad_summary in ({"n_splits": 5.0, "folds": [{"fold": i} for i in range(5)]},                         # a float count
                        {"n_splits": 5, "folds": [{"fold": 0.0}, *[{"fold": i} for i in range(1, 5)]]},       # a float id
                        {"n_splits": 5, "folds": [{"fold": True}, *[{"fold": i} for i in range(1, 5)]]},      # a boolean id
                        {"n_splits": 5, "folds": [{"fold": "1"}, *[{"fold": i} for i in (0, 2, 3, 4)]]}):    # a string id
        with pytest.raises(E.ExperimentsError, match="not a whole number"):
            E._check_folds(protocol, bad_summary, manifest)


def test_the_retained_five_fold_design_is_exported_unchanged(doc):
    design = doc["benchmark"]["design"]
    assert design["n_splits"] == 5 and len(design["folds"]) == 5 and "five-fold" in design["scheme"]
    assert all(len(m["fold_macro_f1"]) == 5 for m in doc["benchmark"]["models"])


def test_a_champion_or_ranking_the_recorded_rule_does_not_give_is_refused(copy_of):
    def swap_champion(sel):
        other = next(r["model"] for r in sel["ranking"] if r["model"] != sel["champion"])
        sel["champion"] = other
    _rewrite(copy_of, "selection.json", swap_champion)
    with pytest.raises(E.ExperimentsError, match="saved champion"):
        export(copy_of)


def test_the_ranking_must_match_the_recomputed_fold_means(copy_of):
    def reverse(sel):
        sel["ranking"] = list(reversed(sel["ranking"]))
    _rewrite(copy_of, "selection.json", reverse)
    with pytest.raises(E.ExperimentsError, match="saved ranking|tied with the best"):
        export(copy_of)


def test_a_modified_model_file_is_refused_before_anything_is_loaded(copy_of):
    victim = copy_of["run_dir"] / "models" / "final"
    file = next(victim.glob("*.joblib"))
    data = bytearray(file.read_bytes())
    data[len(data) // 2] ^= 0x55
    file.write_bytes(bytes(data))
    with pytest.raises(E.ExperimentsError, match="does not match its manifest"):
        export(copy_of)


def test_a_protocol_that_is_not_the_recorded_one_is_refused(evidence, tmp_path):
    changed = json.loads(PROTOCOL_FILE.read_text(encoding="utf-8"))
    changed["folds"]["seed"] = 1
    other = tmp_path / "protocol.json"
    other.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(E.ExperimentsError, match="does not hash to the protocol this run recorded"):
        export(evidence, protocol_path=other)


def test_a_run_made_without_a_committed_protocol_is_not_exported_by_default(evidence):
    # the synthetic run was made with allow_uncommitted_protocol and the code tree of a working copy; a real export demands the record
    manifest = read_json(evidence["run_dir"] / "run_manifest.json")
    committed = manifest["protocol"]["commit_state"].get("tracked") and manifest["protocol"]["commit_state"].get("unchanged_since_commit") \
        and manifest["code"].get("clean_for_run") is True
    if committed:
        pytest.skip("this working copy was clean and committed, so the run qualifies")
    with pytest.raises(E.ExperimentsError, match="committed unchanged|differed from its recorded revision"):
        export(evidence, require_committed=True)


@pytest.mark.parametrize("mutate, match", [
    (lambda m: m["protocol"]["commit_state"].update(tracked=False), "committed unchanged"),
    (lambda m: m["protocol"]["commit_state"].update(tracked=True, unchanged_since_commit=False), "committed unchanged"),
    (lambda m: (m["protocol"]["commit_state"].update(tracked=True, unchanged_since_commit=True), m["code"].update(clean_for_run=False)), "differed from its recorded revision"),
])
def test_the_committed_gate_refuses_a_run_record_without_a_committed_protocol_and_clean_code(copy_of, mutate, match):
    # the record is rewritten (and the bundle manifest and registry repaired), so the gate itself is what refuses, whatever the working copy
    _rewrite(copy_of, "run_manifest.json", mutate)
    with pytest.raises(E.ExperimentsError, match=match):
        export(copy_of, require_committed=True)


def test_the_committed_gate_passes_a_run_record_that_qualifies(copy_of):
    _rewrite(copy_of, "run_manifest.json", lambda m: (m["protocol"]["commit_state"].update(tracked=True, unchanged_since_commit=True), m["code"].update(clean_for_run=True)))
    assert export(copy_of, require_committed=True)["identity"]["run_id"] == "r1"


def test_a_missing_run_or_registry_is_refused(evidence, tmp_path):
    with pytest.raises(E.ExperimentsError, match="no matching"):
        export(evidence, run_id="not-a-run")
    with pytest.raises(E.ExperimentsError, match="no matching"):                  # an absent registry holds no run
        export(evidence, registry_path=tmp_path / "absent.json")


def test_a_historical_figure_whose_source_is_absent_is_not_exported(evidence, tmp_path):
    spec = read_json(evidence["spec"])
    spec["runs"][1]["documents"][0]["quote"] = "a sentence the document does not contain"
    bad = tmp_path / "spec.json"
    write_json(bad, spec)
    with pytest.raises(E.ExperimentsError, match="not present"):
        export(evidence, historical_spec=bad)
    spec = read_json(evidence["spec"])
    spec["runs"][1]["figures"][0]["value"] = 0.999                              # a number the stated fragment does not contain
    write_json(bad, spec)
    with pytest.raises(E.ExperimentsError, match="not tied to '0.999'"):
        export(evidence, historical_spec=bad)


def test_a_historical_label_must_be_tied_to_its_number_by_a_fragment_of_the_quote(evidence, tmp_path):
    bad = tmp_path / "spec.json"
    for edit, match in [(lambda s: s["runs"][1]["figures"][0].pop("anchor"), "not tied"),                                           # no fragment named
                        (lambda s: s["runs"][1]["figures"][0].update(anchor="The figure 0.999 was recorded"), "not tied"),         # fragment not in the quote
                        (lambda s: s["runs"][1]["figures"][0].update(anchor="was recorded"), "not tied"),                          # fragment lacks the number
                        (lambda s: s["runs"][1]["figures"][0].update(value=0.67, shown="0.67"), "not tied"),                       # 0.67 is only the start of 0.674
                        (lambda s: s["runs"][1]["figures"][0].update(value=0.5, shown="0.674"), "not tied"),                       # shown text is not the figure's own value
                        (lambda s: s["runs"][0]["figures"][0].update(meaning="some other value"), "does not point at"),            # label wired to another value
                        (lambda s: s["runs"][0]["figures"][0].pop("meaning"), "does not point at")]:
        spec = read_json(evidence["spec"])
        edit(spec)
        write_json(bad, spec)
        with pytest.raises(E.ExperimentsError, match=match):
            export(evidence, historical_spec=bad)


def test_a_ladder_condition_the_exporter_does_not_describe_is_refused(evidence, tmp_path):
    ladder = copy.deepcopy(LADDER)
    ladder["models"]["Z_new_model"] = {"macro_f1": 0.1}
    path = tmp_path / "ladder.json"
    write_json(path, ladder)
    with pytest.raises(E.ExperimentsError, match="does not describe"):
        export(evidence, ladder_path=path)


def test_the_cli_refuses_without_writing_when_evidence_is_missing(tmp_path):
    out = tmp_path / "out.json"
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "export_experiments.py"), "--registry", str(tmp_path / "none.json"), "--out", str(out)],
                          capture_output=True, text=True, cwd=ROOT)
    assert done.returncode == 2 and "REFUSED" in done.stderr and not out.exists()


# ---- joining the dashboard build ---------------------------------------------------------------------------------------------------

def test_embedding_the_summary_changes_the_build_but_not_the_analysis_release_id(doc, evidence, inputs, tmp_path):
    summary = tmp_path / "experiments_public_v1.json"
    E.write_experiments(doc, summary)
    plain = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"])
    withexp = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"], experiments=(json.loads(summary.read_text(encoding="utf-8")), summary))
    assert plain["meta"]["release"]["id"] == withexp["meta"]["release"]["id"]                       # analysis identity untouched
    assert plain["experiments"] is None and plain["meta"]["evidence"] == {}
    assert withexp["experiments"]["identity"]["experiments_id"] == doc["identity"]["experiments_id"]
    assert withexp["meta"]["evidence"]["experiments"]["id"] == doc["identity"]["experiments_id"]
    assert withexp["meta"]["evidence"]["experiments"]["file_sha256"] == sha256_file(summary)
    assert withexp["meta"]["sources"] == plain["meta"]["sources"]                                     # experiments are not analysis sources
    a, b = tmp_path / "a", tmp_path / "b"
    ma, mb = B.write_bundle(plain, a), B.write_bundle(withexp, b)
    assert ma["release_id"] == mb["release_id"] and ma["build_id"] != mb["build_id"] and "evidence" not in ma and mb["evidence"]["experiments"]["id"] == doc["identity"]["experiments_id"]


def test_the_build_refuses_a_summary_edited_after_export_or_outside_the_allowlist(doc, inputs, tmp_path):
    summary = tmp_path / "s.json"
    edited = copy.deepcopy(doc)
    edited["benchmark"]["models"][0]["mean_macro_f1"] = 0.99                                          # a number changed, identity not recomputed
    with pytest.raises(B.BundleError, match="identity hash"):
        B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"], experiments=(edited, summary))
    leaky = copy.deepcopy(doc)
    leaky["benchmark"].update(case_id="bail1200_5")
    with pytest.raises(B.BundleError, match="not public-safe"):
        B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"], experiments=(leaky, summary))
    wrong = copy.deepcopy(doc)
    wrong["schema"] = "experiments_public_v0"
    wrong["identity"]["experiments_id"] = E.experiments_id(wrong)
    with pytest.raises(B.BundleError, match="schema"):
        B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"], experiments=(wrong, summary))


def test_a_summary_exported_against_a_different_ladder_is_refused(doc, evidence, tmp_path):
    summary = tmp_path / "s.json"
    E.write_experiments(doc, summary)
    other = tmp_path / "ladder.json"
    write_json(other, {**LADDER, "test_grant_rate": 0.1})
    larger = ("std.json", str(other), None, None, None, None, None, str(evidence["assessment"]))
    with pytest.raises(B.BundleError, match="different text-ladder result"):
        B._experiments_section((doc, summary), larger)
    larger_ok = ("std.json", str(evidence["ladder"]), None, None, None, None, None, str(evidence["assessment"]))
    section, record = B._experiments_section((doc, summary), larger_ok)
    assert record["experiments"]["id"] == doc["identity"]["experiments_id"] and section["schema"] == E.SCHEMA
    other_assessment = tmp_path / "assessment.json"
    write_json(other_assessment, {"assessment_version": 2})
    with pytest.raises(B.BundleError, match="different ladder assessment"):
        B._experiments_section((doc, summary), ("std.json", str(evidence["ladder"]), None, None, None, None, None, str(other_assessment)))


def test_the_framing_check_covers_the_experiments_section(doc, inputs, tmp_path):
    summary = tmp_path / "s.json"
    bad = copy.deepcopy(doc)
    bad["benchmark"]["lead"] = "this case shows the result"
    bad["identity"]["experiments_id"] = E.experiments_id(bad)
    with pytest.raises(B.BundleError, match="(?i)this case"):
        B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"], experiments=(bad, summary))


def test_the_sha_of_a_summary_file_is_what_the_record_names(doc, tmp_path):
    summary = tmp_path / "s.json"
    E.write_experiments(doc, summary)
    assert hashlib.sha256(summary.read_bytes()).hexdigest() == sha256_file(summary)
    assert json.loads(summary.read_text(encoding="utf-8")) == doc
    assert not np.isnan(doc["benchmark"]["selection"]["margin_over_runner_up"])
