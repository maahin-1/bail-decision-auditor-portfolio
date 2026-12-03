"""Public-safe aggregate export of the retained development benchmark, for the dashboard's /experiments page (Phase 3).

The exporter reads the VERIFIED saved evidence of one run of experiments/dev_cv_bail1200_v1 (the private bundle under
artifacts/experiments, its registry entry, the committed protocol and the historical-run inventory) and emits a small document
built only from an explicit allowlist of aggregate fields. It refuses, writing nothing, when the evidence does not verify:

  * the bundle manifest must match the files on disk and the registry's copy of its hash (the anchor kept outside the bundle);
  * the protocol file must hash to the protocol the run recorded;
  * the saved out-of-fold predictions must reproduce the exported scores (recomputed here with scikit-learn and numpy): pooled accuracy,
    macro-F1, Brier, log loss, confusion matrix, per-class precision/recall/F1/support and the ten reliability bins; per-fold accuracy,
    macro-F1, Brier and log loss with their means, spread and range; the majority-class baseline accuracy; the champion, tie set and
    ranking the recorded rule gives on those means; and the cohort and fold counts, counted again from the fold manifest. Timings, the
    environment record and the diagnostics are copied from the verified bundle and are not recomputed;
  * every saved pipeline must reload and reproduce its recorded batch (devcv.workflow.verify_run, which checks the manifest first).

Nothing exported identifies a record: no case id, no summary or order text, no per-case prediction, no fitted model, no private path,
and no machine name. The wording of every sentence is the dashboard's own (the benchmark's own notes contain words the dashboard's
framing check forbids). Three identities are reported separately: the analysis release of the dashboard (not touched here), this
document's `experiments_id` (a hash of its own content), and the dashboard build that embeds it.
"""
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn import metrics as skm

from ..audit.report import FORBIDDEN_PHRASES
from ..report.checks import EXTRA_FORBIDDEN_PHRASES
from ..modeling.devcv import inventory as _inventory
from ..modeling.devcv import workflow as _workflow
from ..modeling.devcv.artifacts import Registry, read_json, sha256_file, verify_manifest
from ..modeling.devcv.data import DECISION_WORDS
from ..modeling.devcv.protocol import canonical_sha256, load_protocol, protocol_sha256

SCHEMA = "experiments_public_v1"
TOLERANCE = 1e-9
MODEL_LABELS = {
    "A_constant_train_majority": "Training-majority constant",
    "B_word_tfidf_lr": "Word TF-IDF + logistic regression",
    "C_char_word_lr": "Word + character TF-IDF + logistic regression",
}
CLASS_KEYS = {"bail_denied": "denied", "bail_granted": "granted"}


class ExperimentsError(Exception):
    """The evidence does not verify, or the export would carry something outside the allowlist; nothing is written."""


# --- the allowlist: a typed schema of the exported document. Every position is either a dict (its keys are the ONLY keys allowed there), ---
# --- a one-element list [item] (every item must match `item`, and the list may not be longer than MAX_LIST), or the scalar marker S -----
# --- (a string, number, boolean or null; never an object or a list). Nothing is left free-form, so a nested key, an extra list of ------
# --- per-case values or an object keyed by record id is refused wherever it sits. ----------------------------------------------------
S = "scalar"


def _list_of(item):
    return [item]


ALLOWED = {
    "schema": S, "kind": S,
    "identity": {
        "experiments_id": S, "evidence_state": S, "run_id": S, "protocol_id": S, "protocol_sha256": S, "code_revision": S,
        "frame_sha256": S, "preprocessing_sha256": S, "folds_sha256": S, "models_config_sha256": S, "table_sha256": S,
        "bundle_manifest_sha256": S, "bundle_files": S, "registry_anchor_matches": S,
        "verified_at_export": {"bundle_integrity": S, "fold_pipelines_reloaded": S, "final_pipeline_replayed": S, "pickles_loaded_only_after_integrity": S},
        "environment": {"python": S, "scikit_learn": S, "numpy": S, "pandas": S, "scipy": S, "joblib": S, "cpu_count": S, "gpu_used": S},
        "ladder_source_sha256": S, "ladder_assessment_sha256": S, "historical_spec_sha256": S,
    },
    "benchmark": {
        "title": S, "evaluation_label": S, "lead": S, "limits": _list_of(S), "reading_notes": _list_of(S),
        "cohort": {"rows_in_table": S, "rows_admitted": S, "excluded": _list_of({"label": S, "n": S}), "groups": S, "repeated_input_groups": S,
                   "conflicting_label_groups": S, "label_counts": {"denied": S, "granted": S}, "masked_rows_changed": S,
                   "masked_rows_with_decision_word": S, "median_chars": S},
        "design": {"n_splits": S, "seed": S, "scheme": S, "primary_metric": S, "tie_tolerance": S, "selection_rule": S,
                   "folds": _list_of({"fold": S, "n_train": S, "n_heldout": S, "groups_heldout": S, "denied": S, "granted": S}),
                   "steps": _list_of(S)},
        "models": _list_of({
            "id": S, "label": S, "family": S, "complexity_rank": S, "description": S,
            "fold_macro_f1": _list_of(S), "fold_accuracy": _list_of(S), "fold_majority_baseline_accuracy": _list_of(S),
            "mean_macro_f1": S, "min_macro_f1": S, "max_macro_f1": S, "sd_macro_f1": S, "mean_accuracy": S, "mean_brier": S, "mean_log_loss": S,
            "pooled": {"accuracy": S, "macro_f1": S, "brier": S, "log_loss": S, "n": S, "confusion": _list_of(_list_of(S)),
                       "per_class": {"denied": {"precision": S, "recall": S, "f1": S, "support": S},
                                     "granted": {"precision": S, "recall": S, "f1": S, "support": S}}},
            "reliability": _list_of({"bin": S, "n": S, "mean_stated": S, "observed_granted": S}),
            "timing": {"mean_fit_seconds": S, "mean_scoring_seconds_per_fold": S, "mean_documents_per_second": S, "note": S},
            "undefined_precision_folds": S}),
        "selection": {"champion": S, "provisional": S, "ranking": _list_of({"model": S, "mean_macro_f1": S}), "margin_over_runner_up": S, "runner_up": S,
                      "per_fold_differences": _list_of(S), "folds_favouring_champion": S, "champion_fold_sd": S, "tied_with_best": _list_of(S),
                      "rule": S, "caveat": S},
        "final_refit": {"model": S, "fit_seconds": S, "scoring_seconds_in_sample": S, "rows": S, "note": S},
        "replay": {"fold_pipelines_checked": S, "fold_pipelines_match": S, "max_abs_probability_difference": S,
                   "final_pipeline_match": S, "final_kind": S, "note": S, "contract": S},
        "diagnostics": {"near_duplicate": {"threshold": S, "held_out_cases_at_or_above": S, "highest_similarity": S, "note": S},
                        "shared_metadata": {"title_values_shared": S, "cases_sharing_title": S, "cases_with_title_mate_in_other_fold": S,
                                            "name_values_shared": S, "cases_sharing_name": S, "cases_with_name_mate_in_other_fold": S, "note": S},
                        "token_level_groups": {"additional_merges": S, "groups_spanning_folds": S, "note": S},
                        "decision_wording_among_strongest_terms": {"checked": S, "found": S, "terms": _list_of(S), "note": S}},
        "not_available": _list_of(S),
    },
    "historical": _list_of({
        "id": S, "group": S, "title": S, "date": S, "task": S, "population": S, "evidence_state": S, "state_label": S,
        "original_artifacts_absent": _list_of(S), "figures": _list_of({"label": S, "value": S, "kind": S, "source": S}),
        "note": S, "comparability": S, "not_recreated": S}),
    "leakage_lab": {"title": S, "lead": S, "head_chars": S, "tail_chars": S,
                    "conditions": _list_of({"key": S, "label": S, "input": S, "masking": S}),
                    "gates_explained": _list_of({"gate": S, "question": S, "note": S}), "contrast": S,
                    "illustrations": _list_of({"title": S, "kind": S, "assumption": S, "failure": S, "response": S}), "illustrations_note": S},
}

PATH = re.compile(r"(?:[A-Za-z]:[\\/]|/Users/|/home/|\\\\|(?:^|[\s\"'(=])/(?:mnt|var|tmp|opt|etc|srv|root|data|workspace|proc)/|~/)", re.IGNORECASE)
RECORD_ID = re.compile(r"\b(?:bail1200|ildc|awshc)_[\w-]+", re.IGNORECASE)
KEY_ID = re.compile(r"^\d{2,}$")           # a key that is a bare number is a record id, not a field name
FORBIDDEN_KEYS = {"case_id", "case_ids", "id_list", "text", "summary", "fact_summary", "order_uid", "cnr", "predictions", "pred", "p_granted",
                  "oof_probabilities", "probabilities", "errors", "hostname", "processor", "platform"}
FORBIDDEN_KEY_PARTS = ("accused_name", "accused_gender", "case_title", "judge")   # the dashboard's own forbidden key fragments
MAX_STRING = 320            # the longest sentence this document carries is 293; a typical whole summary is longer
MAX_LIST = 64               # the longest list is the folds' or bins' ten; a per-case list would be far longer
FRAMING_PHRASES = tuple(FORBIDDEN_PHRASES) + tuple(EXTRA_FORBIDDEN_PHRASES)


def check_allowlist(node, tree, path="") -> list:
    """The document must match the typed schema above: no key outside it at any depth, a scalar where a scalar is expected, a bounded
    list of matching items where a list is expected."""
    problems = []
    if tree == S:
        if isinstance(node, (dict, list)):
            problems.append(f"{path or '/'}: expected a single value, found {'an object' if isinstance(node, dict) else 'a list'}")
        return problems
    if isinstance(tree, list):
        if not isinstance(node, list):
            return [f"{path or '/'}: expected a list"]
        if len(node) > MAX_LIST:
            problems.append(f"{path or '/'}: a list of {len(node)} items (the limit is {MAX_LIST}; per-case lists are not exported)")
            return problems
        for i, value in enumerate(node):
            problems += check_allowlist(value, tree[0], f"{path}[{i}]")
        return problems
    if not isinstance(node, dict):
        return [f"{path or '/'}: expected an object"]
    for key, value in node.items():
        if key not in tree:
            problems.append(f"{path}/{key}: not on the allowlist")
        else:
            problems += check_allowlist(value, tree[key], f"{path}/{key}")
    return problems


def content_problems(node, path="") -> list:
    """Things that must not appear anywhere in the document, whatever the position: identifying keys (including keys that are record
    ids or paths), record ids, paths, long text, framing phrases the dashboard forbids."""
    problems = []
    if isinstance(node, dict):
        for key, value in node.items():
            k = str(key)
            low = k.lower()
            if low in FORBIDDEN_KEYS or any(part in low for part in FORBIDDEN_KEY_PARTS):
                problems.append(f"{path}/{k}: forbidden key")
            if KEY_ID.match(k) or RECORD_ID.search(k) or PATH.search(k):
                problems.append(f"{path}/{k}: a key that looks like a record id or a path")
            problems += content_problems(value, f"{path}/{k}")
    elif isinstance(node, list):
        if len(node) > MAX_LIST:
            problems.append(f"{path}: a list of {len(node)} items")
        for i, value in enumerate(node):
            problems += content_problems(value, f"{path}[{i}]")
    elif isinstance(node, str):
        if PATH.search(node):
            problems.append(f"{path}: looks like a machine path")
        if RECORD_ID.search(node):
            problems.append(f"{path}: contains a record id")
        if len(node) > MAX_STRING:
            problems.append(f"{path}: a string of {len(node)} characters (could be source text)")
        low = node.lower()
        problems.extend(f"{path}: forbidden phrase {p!r}" for p in FRAMING_PHRASES if p in low)   # the dashboard's own framing rules
    elif isinstance(node, float) and not math.isfinite(node):
        problems.append(f"{path}: non-finite number")
    return problems


def public_problems(doc: dict) -> list:
    return check_allowlist(doc, ALLOWED) + content_problems(doc)


def experiments_id(doc: dict) -> str:
    body = json.loads(json.dumps(doc))
    body.get("identity", {}).pop("experiments_id", None)
    return canonical_sha256(body)[:16]


# --- evidence ---------------------------------------------------------------------------------------------------------------------

def _select_run(registry: Registry, run_id) -> dict:
    runs = registry.load()["runs"]
    if run_id:
        chosen = [r for r in runs if r["run_id"] == run_id]
    else:
        chosen = [r for r in runs if r.get("kind") == "development_cv"][-1:]
    if not chosen:
        raise ExperimentsError("the registry has no matching development run")
    return chosen[0]


def _recompute(run_dir: Path, metrics: dict, folds: pd.DataFrame) -> dict:
    """Recompute accuracy, macro-F1 (per fold and pooled), confusion matrices, Brier and log loss from the saved out-of-fold file and
    require them to match metrics.json. Returns per-model pooled recomputed values."""
    oof = pd.read_parquet(run_dir / "predictions_oof.parquet")
    fold_of = folds.set_index("case_id")["fold"]
    out = {}
    for model_id, entry in metrics["models"].items():
        part = oof[oof["model_id"] == model_id]
        if part["case_id"].nunique() != len(part) or len(part) != len(folds):
            raise ExperimentsError(f"{model_id}: out-of-fold predictions do not cover every case exactly once")
        if not (part["fold"].to_numpy() == part["case_id"].map(fold_of).to_numpy()).all():
            raise ExperimentsError(f"{model_id}: out-of-fold predictions disagree with the fold manifest")
        y, p, prob = part["label"].to_numpy(), part["pred"].to_numpy(), part["p_granted"].to_numpy()
        clipped = np.clip(prob, 1e-15, 1 - 1e-15)
        pooled = {"accuracy": float(skm.accuracy_score(y, p)), "macro_f1": float(skm.f1_score(y, p, average="macro", labels=[0, 1], zero_division=0)),
                  "brier": float(skm.brier_score_loss(y, prob)), "log_loss": float(skm.log_loss(y, clipped, labels=[0, 1])),
                  "confusion": skm.confusion_matrix(y, p, labels=[0, 1]).tolist()}
        saved = entry["pooled"]
        for key in ("accuracy", "macro_f1", "brier", "log_loss"):
            _same(f"{model_id}: pooled {key}", saved[key], pooled[key])
        if saved["confusion"]["matrix"] != pooled["confusion"]:
            raise ExperimentsError(f"{model_id}: saved confusion matrix does not match the out-of-fold predictions")
        if saved["n"] != len(part):
            raise ExperimentsError(f"{model_id}: the pooled case count is not the number of out-of-fold predictions")

        # per-class precision, recall, F1 and support on the pooled predictions
        prec, rec, f1, sup = skm.precision_recall_fscore_support(y, p, labels=[0, 1], zero_division=0)
        for i, name in enumerate(("bail_denied", "bail_granted")):
            for key, value in (("precision", prec[i]), ("recall", rec[i]), ("f1", f1[i]), ("support", sup[i])):
                _same(f"{model_id}: pooled {name} {key}", saved["per_class"][name][key], float(value))

        # reliability bins: ten equal-width bins of the stated probability
        edges = np.linspace(0.0, 1.0, 11)
        index = np.minimum(np.digitize(prob, edges[1:-1], right=False), 9)
        saved_bins = saved["reliability"]
        if len(saved_bins) != 10:
            raise ExperimentsError(f"{model_id}: the reliability table does not have ten bins")
        for b in range(10):
            mask = index == b
            n = int(mask.sum())
            if saved_bins[b]["n"] != n:
                raise ExperimentsError(f"{model_id}: reliability bin {b} holds {saved_bins[b]['n']} cases, the predictions give {n}")
            if n:
                _same(f"{model_id}: reliability bin {b} mean stated", saved_bins[b]["mean_predicted"], float(prob[mask].mean()))
                _same(f"{model_id}: reliability bin {b} observed granted", saved_bins[b]["observed_granted_share"], float(y[mask].mean()))

        # per-fold scores and their fold means, spread and range (sample standard deviation across folds, as the protocol states)
        fold_ids = sorted(part["fold"].unique())
        per_fold = {"macro_f1": [], "accuracy": [], "brier": [], "log_loss": []}
        for f in fold_ids:
            g = part[part["fold"] == f]
            gy, gp, gprob = g["label"].to_numpy(), g["pred"].to_numpy(), g["p_granted"].to_numpy()
            per_fold["macro_f1"].append(float(skm.f1_score(gy, gp, average="macro", labels=[0, 1], zero_division=0)))
            per_fold["accuracy"].append(float(skm.accuracy_score(gy, gp)))
            per_fold["brier"].append(float(skm.brier_score_loss(gy, gprob)))
            per_fold["log_loss"].append(float(skm.log_loss(gy, np.clip(gprob, 1e-15, 1 - 1e-15), labels=[0, 1])))
        if len(entry["per_fold"]) != len(fold_ids):
            raise ExperimentsError(f"{model_id}: the saved per-fold scores do not cover every fold")
        for key in ("macro_f1", "accuracy"):
            for f, (saved_value, value) in enumerate(zip([r[key] for r in entry["per_fold"]], per_fold[key])):
                _same(f"{model_id}: fold {f} {key}", saved_value, value)
        for key, values in per_fold.items():
            v = np.asarray(values)
            saved_agg = entry["aggregate"][key]
            _same(f"{model_id}: mean fold {key}", saved_agg["mean"], float(v.mean()))
            _same(f"{model_id}: fold {key} minimum", saved_agg["min"], float(v.min()))
            _same(f"{model_id}: fold {key} maximum", saved_agg["max"], float(v.max()))
            _same(f"{model_id}: fold {key} spread", saved_agg["sd"], float(v.std(ddof=1)))
        out[model_id] = {"pooled": pooled, "per_fold": per_fold, "mean_macro_f1": float(np.mean(per_fold["macro_f1"])),
                         "mean_log_loss": float(np.mean(per_fold["log_loss"]))}

    # the constant model IS the training-majority baseline: its per-fold accuracy is the baseline every model row repeats
    constant = next((m for m in out if m.startswith("A_")), None)
    if constant is not None:
        for model_id, entry in metrics["models"].items():
            for f, row in enumerate(entry["per_fold"]):
                _same(f"{model_id}: fold {f} majority-class baseline accuracy", row["constant_baseline_accuracy"], out[constant]["per_fold"]["accuracy"][f])
    return out


def _same(what: str, saved, recomputed) -> None:
    if saved is None or abs(float(saved) - float(recomputed)) > TOLERANCE:
        raise ExperimentsError(f"{what}: the saved value {saved} is not what the out-of-fold predictions give ({recomputed})")


def _check_selection(selection: dict, recomputed: dict, protocol: dict, metrics: dict) -> None:
    """Apply the recorded rule to the RECOMPUTED fold means and require the saved champion, tie set and ranking to agree."""
    tolerance = protocol["selection"]["tie_tolerance"]
    rank = {m: entry["complexity_rank"] for m, entry in metrics["models"].items()}
    means = {m: r["mean_macro_f1"] for m, r in recomputed.items()}
    best = max(means.values())
    tied = sorted(m for m, v in means.items() if best - v <= tolerance + 1e-12)
    champion = min(tied, key=lambda m: (rank[m], recomputed[m]["mean_log_loss"], m))
    if selection["champion"] != champion:
        raise ExperimentsError(f"the saved champion is {selection['champion']}; the recorded rule on the recomputed fold means gives {champion}")
    if sorted(selection["tied_with_best"]) != tied:
        raise ExperimentsError("the saved set of models tied with the best does not match the recorded rule on the recomputed fold means")
    if [r["model"] for r in selection["ranking"]] != [m for m, _ in sorted(means.items(), key=lambda kv: -kv[1])]:
        raise ExperimentsError("the saved ranking does not match the recomputed fold means")
    for r in selection["ranking"]:
        _same(f"ranking mean macro-F1 of {r['model']}", r["mean_macro_f1"], means[r["model"]])


def _check_folds(protocol: dict, fold_summary: dict, folds: pd.DataFrame) -> int:
    """The number of folds is stated in four places that must agree: the recorded protocol, the fold summary's declared split count, the
    fold ids listed in that summary, and the fold ids actually assigned in the fold manifest. A duplicate, missing or extra summary
    fold id, or a declared count that differs from the manifest, is refused. Returns the agreed count."""
    n_protocol = protocol["folds"]["n_splits"]
    summary_ids = [f["fold"] for f in fold_summary["folds"]]
    for value in (n_protocol, fold_summary["n_splits"], *summary_ids):
        if type(value) is not int:
            raise ExperimentsError(f"a fold count or fold id is not a whole number ({value!r})")
    manifest_ids = sorted(int(i) for i in folds["fold"].unique())
    if len(summary_ids) != len(set(summary_ids)):
        raise ExperimentsError(f"the fold summary lists a fold id more than once ({sorted(summary_ids)})")
    if set(summary_ids) != set(manifest_ids):
        missing, extra = sorted(set(manifest_ids) - set(summary_ids)), sorted(set(summary_ids) - set(manifest_ids))
        raise ExperimentsError(f"the fold summary and the fold manifest name different folds (missing from the summary {missing}, not in the manifest {extra})")
    if manifest_ids != list(range(len(manifest_ids))):
        raise ExperimentsError(f"the fold manifest does not number its folds 0 to {len(manifest_ids) - 1} ({manifest_ids})")
    declared = fold_summary["n_splits"]
    if not (n_protocol == declared == len(manifest_ids) == len(summary_ids)):
        raise ExperimentsError(f"the number of folds disagrees: protocol {n_protocol}, fold summary declares {declared}, "
                               f"{len(summary_ids)} folds listed, {len(manifest_ids)} in the fold manifest")
    return len(manifest_ids)


def _check_cohort(dataset: dict, fold_summary: dict, folds: pd.DataFrame) -> None:
    """The cohort and fold counts the page shows are counted again from the fold manifest (one row per admitted record)."""
    n = len(folds)
    labels = folds["label"].value_counts()
    checks = [("admitted rows", dataset["rows_admitted"], n),
              ("denied records", dataset["label_counts"]["bail_denied(0)"], int(labels.get(0, 0))),
              ("granted records", dataset["label_counts"]["bail_granted(1)"], int(labels.get(1, 0))),
              ("groups", dataset["groups"]["n_groups"], int(folds["group_id"].nunique())),
              ("excluded rows", dataset["rows_in_table"] - dataset["rows_admitted"],
               sum(dataset["excluded_by_status"].values()) + dataset["rows_usable_but_out_of_phase_scope"])]
    for f in fold_summary["folds"]:
        held = folds[folds["fold"] == f["fold"]]
        checks += [(f"fold {f['fold']} held-out records", f["n_heldout"], len(held)), (f"fold {f['fold']} training records", f["n_train"], n - len(held)),
                   (f"fold {f['fold']} held-out groups", f["groups_heldout"], int(held["group_id"].nunique())),
                   (f"fold {f['fold']} held-out denied", f["class_counts_heldout"]["bail_denied(0)"], int((held["label"] == 0).sum())),
                   (f"fold {f['fold']} held-out granted", f["class_counts_heldout"]["bail_granted(1)"], int((held["label"] == 1).sum()))]
    for what, saved, counted in checks:
        if saved != counted:
            raise ExperimentsError(f"{what}: the manifest records {saved}, the fold manifest gives {counted}")
    held_groups = folds.groupby("group_id")["fold"].nunique()
    if int((held_groups > 1).sum()):
        raise ExperimentsError("a group of identical inputs spans more than one fold in the fold manifest")


def _decision_terms(cues: dict, top: int = 15) -> dict:
    if not cues.get("available"):
        return {"checked": 0, "found": 0, "terms": [], "note": "the final pipeline has no word block to inspect"}
    terms = [c["term"] for key in ("toward_bail_granted", "toward_bail_denied") for c in cues[key][:top]]
    found = sorted({t for t in terms if DECISION_WORDS.search(t)})
    return {"checked": len(terms), "found": len(found), "terms": found,
            "note": "Single decision words among the model's 30 strongest word cues (15 per side). The words are shown, no surrounding text."}


def _models(metrics: dict, pooled_check: dict, protocol: dict) -> list:
    cfg = {m["id"]: m for m in protocol["models"]}
    out = []
    for model_id, entry in metrics["models"].items():
        agg, pooled, timing = entry["aggregate"], entry["pooled"], entry["timing"]
        per_class = {CLASS_KEYS[name]: {k: pooled["per_class"][name][k] for k in ("precision", "recall", "f1", "support")} for name in CLASS_KEYS}
        out.append({
            "id": model_id, "label": MODEL_LABELS.get(model_id, model_id), "family": entry["family"], "complexity_rank": entry["complexity_rank"],
            "description": {"A_constant_train_majority": "Always answers with the more common class of its own training folds, and states that class's share as its probability. The class is chosen from training labels only, so on a fold with a different mix its accuracy can fall below one half.",
                            "B_word_tfidf_lr": "The project's existing lexical baseline: word and word-pair TF-IDF with class-balanced logistic regression.",
                            "C_char_word_lr": "Model B plus a character 2-5 gram TF-IDF block, with the same class-balanced logistic regression. One fixed configuration, no search."}.get(model_id, cfg[model_id]["description"]),
            "fold_macro_f1": [f["macro_f1"] for f in entry["per_fold"]], "fold_accuracy": [f["accuracy"] for f in entry["per_fold"]],
            "fold_majority_baseline_accuracy": [f["constant_baseline_accuracy"] for f in entry["per_fold"]],
            "mean_macro_f1": agg["macro_f1"]["mean"], "min_macro_f1": agg["macro_f1"]["min"], "max_macro_f1": agg["macro_f1"]["max"], "sd_macro_f1": agg["macro_f1"]["sd"],
            "mean_accuracy": agg["accuracy"]["mean"], "mean_brier": agg["brier"]["mean"], "mean_log_loss": agg["log_loss"]["mean"],
            "pooled": {"accuracy": pooled["accuracy"], "macro_f1": pooled["macro_f1"], "brier": pooled["brier"], "log_loss": pooled["log_loss"],
                       "per_class": per_class, "confusion": pooled["confusion"]["matrix"], "n": pooled["n"]},
            "reliability": [{"bin": r["bin"], "n": r["n"], "mean_stated": r["mean_predicted"], "observed_granted": r["observed_granted_share"]} for r in pooled["reliability"]],
            "timing": {"mean_fit_seconds": timing["mean_fit_seconds"], "mean_scoring_seconds_per_fold": timing["mean_predict_seconds_per_fold"],
                       "mean_documents_per_second": timing["mean_docs_per_second"],
                       "note": "Wall-clock on one machine, CPU only. Indicative; another machine will differ."},
            "undefined_precision_folds": agg["per_class"]["bail_denied"]["precision"].get("folds_with_undefined_value", 0) if model_id.startswith("A_") else 0,
        })
    return out


def _historical(spec_path: Path, repo_root: Path) -> list:
    spec = read_json(spec_path)
    inventory = _inventory.build_inventory(spec_path, repo_root)
    runs = {r["run_id"]: r for r in inventory["runs"]}
    out = []
    for item in spec["runs"]:
        run = runs[item["run_id"]]
        figures = []
        for fig in item.get("figures", []):
            if "document" in fig:
                doc = run["documented_figures"][fig["document"]]
                if not doc["quote_verified_verbatim"]:
                    raise ExperimentsError(f"{item['run_id']}: the quoted source for '{fig['label']}' is not present, so the figure is not exported")
                shown = fig.get("shown") or format(fig["value"], "g")
                quote = re.sub(r"[*`]", "", doc["quote"])
                anchor = fig.get("anchor")
                # the number must sit in a stated fragment of the quote, and that fragment is what ties the label to the number
                # the shown text must be the figure's own value, and it must appear in the fragment as a whole number (0.67 is not found in 0.674)
                whole = re.search(r"(?<![\d.])" + re.escape(shown) + r"(?![\d])(?!\.\d)", anchor) if anchor else None
                if not anchor or anchor not in quote or not whole or abs(float(shown) - float(fig["value"])) > 1e-9:
                    raise ExperimentsError(f"{item['run_id']}: '{fig['label']}' is not tied to '{shown}' by a verbatim fragment of its quoted source")
                figures.append({"label": fig["label"], "value": fig["value"], "kind": "documented summary", "source": doc["source"]})
            else:
                read = run["values_read_from_artifacts"][fig["artifact_value"]]
                if fig.get("meaning") != read.get("meaning"):
                    raise ExperimentsError(f"{item['run_id']}: '{fig['label']}' does not point at the artifact value it describes")
                if not read.get("found"):
                    raise ExperimentsError(f"{item['run_id']}: '{fig['label']}' could not be read from its artifact")
                figures.append({"label": fig["label"], "value": read["value"], "kind": "read from saved result file", "source": read["artifact"]})
        out.append({"id": item["run_id"], "group": item["group"], "title": item["title"], "date": item.get("date"), "task": item.get("task"),
                    "population": item.get("data_population"), "evidence_state": run["evidence_state"],
                    "state_label": {"artifact_available": "Saved result file present", "historical_summary_only": "Historical summary only: original artifacts absent",
                                    "partially_available": "Partly available", "missing": "Missing"}[run["evidence_state"]],
                    "original_artifacts_absent": [a["path"] for a in run["expected_artifacts"] if not a["present"]],
                    "figures": figures, "note": item["public_note"], "comparability": item["comparability"],
                    "not_recreated": "No figure of this run was recomputed or reconstructed."})
    return out, sha256_file(spec_path)


def _conditions(ladder: dict) -> list:
    from ..awsdata.ladder import STRUCTURED
    from ..awsdata.modeltext import HEAD_CHARS, TAIL_CHARS
    text = {
        "A_court_only": ("Court only", "The court's name and nothing else.", "none"),
        "B_structured": ("Structured fields", f"Court, bail type, offence category and decision year ({', '.join(STRUCTURED)}); no order text.", "none"),
        "C_text_plus_structured": ("Start of the order + structured fields", f"The structured fields above plus word-weight features of the first {HEAD_CHARS:,} characters of the order, after known decision phrases were masked.", "phrase mask only"),
        "T_tail_control": ("End of the order (control)", f"Only the last {TAIL_CHARS:,} characters of the order, not masked. The closing paragraphs of an order state its outcome, so this model is a deliberate leakage control, not a candidate.", "none; outcome-bearing by design"),
    }
    out = []
    for key in ladder["models"]:
        if key not in text:
            raise ExperimentsError(f"the ladder has a condition ({key}) this exporter does not describe")
        label, description, masking = text[key]
        out.append({"key": key, "label": label, "input": description, "masking": masking})
    return out, HEAD_CHARS, TAIL_CHARS


ILLUSTRATIONS = [
    {"title": "Mixed applications", "kind": "illustrative paraphrase", "assumption": "One document decides several applications, and a reader takes one outcome for all.",
     "failure": "A text model sees wording for several applications in one summary and cannot tell which result the label belongs to.",
     "response": "The benchmark carries one source label per record and does not try to separate applications."},
    {"title": "Ancillary relief versus the principal request", "kind": "illustrative paraphrase", "assumption": "The label records the headline request.",
     "failure": "A request for an ancillary direction is allowed while the principal request is refused, and the summary's wording mixes both.",
     "response": "The label is the source's own annotation; whether it reads the principal request is not verified here."},
    {"title": "Another accused's charges", "kind": "illustrative paraphrase", "assumption": "Every offence named in a summary belongs to the applicant.",
     "failure": "Charges against a co-accused are read as the applicant's, so offence features describe the wrong person.",
     "response": "The benchmark models read only the masked summary, not extracted offence sections, so this error is not corrected there."},
    {"title": "Appeal and bail inversion", "kind": "illustrative paraphrase", "assumption": "Allowed means bail granted.",
     "failure": "When the state appeals a grant of bail, an appeal that is allowed means bail was cancelled. The same word reverses the meaning.",
     "response": "The court comparison leaves out orders whose heading shows a cancellation cue, found by a rule no human has validated, so it may miss some. The benchmark keeps the source label unchanged."},
    {"title": "Sparse extraction", "kind": "illustrative paraphrase", "assumption": "A short summary holds enough of the facts.",
     "failure": "A one-line summary leaves little beyond the offence name, so a model leans on whatever wording remains.",
     "response": "Summaries are short (the median length is reported with the cohort); the benchmark states this limit and adds no text."},
]


def build_experiments(registry_path, protocol_path, historical_spec, ladder_path, ladder_assessment_path, repo_root, run_id=None,
                      require_committed=True) -> dict:
    """Verify the evidence and return the public document (not yet written). The run is the registry's latest development run (or
    `run_id`); its directory is the repository-relative path the registry recorded. `require_committed=False` is for tests of the
    exporter itself: a real export always requires a protocol committed before the run and code equal to its recorded revision."""
    registry_path, repo_root = Path(registry_path), Path(repo_root)
    registry = Registry(registry_path)
    entry = _select_run(registry, run_id)
    run_dir = repo_root / entry["path"]
    if not run_dir.is_dir():
        raise ExperimentsError("the run directory the registry names does not exist here")
    if read_json(run_dir / "run_manifest.json")["run_id"] != entry["run_id"]:
        raise ExperimentsError("the run directory is not the run the registry names")

    # 1. the bundle verifies against its manifest and against the registry copy of the manifest hash
    bundle_manifest = run_dir / "bundle_manifest.json"
    integrity = verify_manifest(run_dir, read_json(bundle_manifest)["files"])
    if not integrity["ok"]:
        raise ExperimentsError(f"the run bundle does not match its manifest (changed {integrity['changed'][:3]}, missing {integrity['missing'][:3]}, unexpected {integrity['unexpected'][:3]})")
    if sha256_file(bundle_manifest) != entry["bundle_manifest_sha256"]:
        raise ExperimentsError("the bundle manifest does not match the hash the registry recorded for this run")

    manifest = read_json(run_dir / "run_manifest.json")
    # 2. the protocol file is the protocol the run recorded
    protocol = load_protocol(protocol_path)
    if protocol_sha256(protocol) != manifest["protocol"]["sha256"] or entry["protocol_sha256"] != manifest["protocol"]["sha256"]:
        raise ExperimentsError("the protocol file does not hash to the protocol this run recorded")
    if require_committed:
        if not (manifest["protocol"]["commit_state"].get("tracked") and manifest["protocol"]["commit_state"].get("unchanged_since_commit")):
            raise ExperimentsError("the run was not made from a protocol committed unchanged before the run")
        if manifest["code"].get("clean_for_run") is not True:
            raise ExperimentsError("the run was made from code that differed from its recorded revision")

    # 3. the exported numbers are what the saved predictions give
    metrics = read_json(run_dir / "metrics.json")
    folds = pd.read_csv(run_dir / "fold_manifest.csv")
    dataset = read_json(run_dir / "dataset_manifest.json")
    fold_summary = read_json(run_dir / "fold_summary.json")
    selection = read_json(run_dir / "selection.json")
    n_folds = _check_folds(protocol, fold_summary, folds)
    fold_word = {5: "five"}.get(n_folds, str(n_folds))
    pooled_check = _recompute(run_dir, metrics, folds)
    _check_cohort(dataset, fold_summary, folds)
    _check_selection(selection, pooled_check, protocol, metrics)
    if dataset["frame_sha256"] != manifest["dataset"]["frame_sha256"] or fold_summary["folds_sha256"] != manifest["folds"]["sha256"]:
        raise ExperimentsError("the dataset or fold manifest does not carry the hashes recorded in the run manifest")

    # 4. every pickle reloads and reproduces its batch (verify_run checks the bundle before opening any file)
    verification = _workflow.verify_run(run_dir, registry_path=registry_path)
    if not verification["all_checks_passed"]:
        raise ExperimentsError("the saved pipelines did not reload and reproduce their recorded batches")
    fold_items = verification["fold_pipeline_reload"]["items"]

    models = _models(metrics, pooled_check, protocol)
    champion = selection["champion"]
    by_id = {m["id"]: m for m in models}
    ranking = [{"model": r["model"], "mean_macro_f1": r["mean_macro_f1"]} for r in selection["ranking"]]
    runner = next(r["model"] for r in ranking if r["model"] != champion) if ranking[0]["model"] == champion else ranking[0]["model"]
    diffs = [c - r for c, r in zip(by_id[champion]["fold_macro_f1"], by_id[runner]["fold_macro_f1"])]
    cues = read_json(run_dir / "error_analysis.json")["lexical_cues"]
    related = metrics["related_matter_diagnostic"]["fields"]
    near = metrics["near_duplicate_diagnostic"]["per_fold"]
    token = metrics["token_level_grouping_diagnostic"]
    final = manifest["artifacts"]["final_pipeline"]
    env = manifest["environment"]
    historical, spec_sha = _historical(Path(historical_spec), repo_root)
    ladder = read_json(ladder_path)
    conditions, head_chars, tail_chars = _conditions(ladder)

    doc = {
        "schema": SCHEMA, "kind": "public aggregate summary of one verified development run",
        "identity": {
            "experiments_id": "", "evidence_state": "reproducible artifact available (private bundle; aggregates only are exported)",
            "run_id": manifest["run_id"], "protocol_id": protocol["protocol_id"], "protocol_sha256": manifest["protocol"]["sha256"],
            "code_revision": manifest["code"]["revision"], "frame_sha256": manifest["dataset"]["frame_sha256"],
            "preprocessing_sha256": manifest["dataset"]["preprocessing_sha256"], "folds_sha256": manifest["folds"]["sha256"],
            "models_config_sha256": manifest["models_config_sha256"], "table_sha256": manifest["dataset"]["table"]["sha256"],
            "bundle_manifest_sha256": entry["bundle_manifest_sha256"], "bundle_files": entry["bundle_files"], "registry_anchor_matches": True,
            "verified_at_export": {"bundle_integrity": True, "fold_pipelines_reloaded": len(fold_items), "final_pipeline_replayed": bool(verification["final_pipeline_replay"]["match"]),
                                   "pickles_loaded_only_after_integrity": True},
            "environment": {k: env[k] for k in ("python", "scikit_learn", "numpy", "pandas", "scipy", "joblib", "cpu_count", "gpu_used")},
            "ladder_source_sha256": sha256_file(ladder_path),
            "ladder_assessment_sha256": sha256_file(ladder_assessment_path), "historical_spec_sha256": spec_sha,
        },
        "benchmark": {
            "title": "Development benchmark: three fixed CPU models on source-annotated Bail1200 summaries",
            "evaluation_label": "Development / cross-validation on previously exposed data",
            "lead": "Do three fixed models agree with the dataset's own outcome label on held-out records, and which one should be the provisional champion for an offline pipeline demonstration?",
            "limits": [
                "This measures agreement with the source's own annotation of each outcome. It is not verified legal accuracy, and it does not estimate what will happen in any pending matter.",
                "Every record has been used in earlier work. This is not a new untouched test, and its scores are not comparable with the historical mixed-source experiments below.",
                "The champion was chosen on the same folds that score it, so its score is optimistic by an unknown amount. It is not an unbiased estimate for new data.",
                "Outcome-phrase masking removes known decision wording. It does not show the remaining text is free of the outcome, and no court, time or related-matter holdout was used.",
                "Probabilities are shown as fitted and are uncalibrated. Spread across folds is variation, not a confidence interval.",
            ],
            "reading_notes": [
                f"Fold means are the average of {fold_word} per-fold scores and are the selection metric. Combined out-of-fold scores pool every held-out result once; they are a descriptive summary and not the selection metric.",
                "The constant model is the training-majority baseline: it picks its class from each fold's training labels and is then scored on that fold's held-out labels.",
            ],
            "cohort": {
                "rows_in_table": dataset["rows_in_table"], "rows_admitted": dataset["rows_admitted"],
                "excluded": [{"label": "Quarantined ILDC rows (inferred bail target, not usable as a label)", "n": dataset["excluded_by_status"].get("quarantined_inferred", 0)},
                             {"label": "Usable but outside this phase's scope", "n": dataset["rows_usable_but_out_of_phase_scope"]}],
                "groups": dataset["groups"]["n_groups"], "repeated_input_groups": dataset["groups"]["n_groups_with_repeated_input"],
                "conflicting_label_groups": dataset["groups"]["n_conflicting_label_groups"],
                "label_counts": {"denied": dataset["label_counts"]["bail_denied(0)"], "granted": dataset["label_counts"]["bail_granted(1)"]},
                "masked_rows_changed": dataset["masking"]["rows_changed_by_masking"],
                "masked_rows_with_decision_word": dataset["masking"]["rows_still_containing_a_decision_word"], "median_chars": dataset["text"]["chars_median"],
            },
            "design": {"n_splits": n_folds, "seed": fold_summary["seed"],
                       "scheme": f"Stratified, grouped {fold_word}-fold cross-validation: records with identical normalized input stay in one fold.",
                       "primary_metric": f"Macro-F1 (mean of the denied-class and granted-class F1), averaged with equal weight over the {fold_word} folds",
                       "tie_tolerance": protocol["selection"]["tie_tolerance"],
                       "selection_rule": "Highest mean fold macro-F1. Models within 0.005 of it tie, and the simpler model wins a tie. The tolerance is a fixed engineering margin, not a statistical threshold.",
                       "folds": [{"fold": f["fold"], "n_train": f["n_train"], "n_heldout": f["n_heldout"], "groups_heldout": f["groups_heldout"],
                                  "denied": f["class_counts_heldout"]["bail_denied(0)"], "granted": f["class_counts_heldout"]["bail_granted(1)"]} for f in fold_summary["folds"]],
                       "steps": ["Admit only source-annotated Bail1200 records; quarantined rows stay out", "Mask known outcome phrases in each summary", f"Group identical normalized inputs and assign groups to {fold_word} folds",
                                 "Fit every vectorizer and model on the training folds only", f"Score the held-out fold; repeat for all {fold_word} folds", "Pick the provisional champion by the recorded rule",
                                 "Refit the champion on all admitted records and save every pipeline", "Reload each saved pipeline and replay its recorded batch"]},
            "models": models,
            "selection": {"champion": champion, "provisional": True, "ranking": ranking, "runner_up": runner, "margin_over_runner_up": float(np.mean(diffs)),
                          "per_fold_differences": diffs, "folds_favouring_champion": int(sum(d > 0 for d in diffs)), "champion_fold_sd": by_id[champion]["sd_macro_f1"],
                          "tied_with_best": selection["tied_with_best"], "rule": "recorded before the run; see the design above",
                          "caveat": "Provisional. Selection and evaluation use the same folds, and the lead over the runner-up is small beside the champion's own fold-to-fold spread, so superiority is not established."},
            "final_refit": {"model": champion, "fit_seconds": final["fit_seconds"], "scoring_seconds_in_sample": final["predict_seconds"], "rows": final["n_rows"],
                            "note": "Refitted once on every admitted record. Its own score is not an evaluation."},
            "replay": {"fold_pipelines_checked": len(fold_items), "fold_pipelines_match": all(i["match"] for i in fold_items),
                       "max_abs_probability_difference": max(i["max_abs_probability_diff"] for i in fold_items),
                       "final_pipeline_match": bool(verification["final_pipeline_replay"]["match"]),
                       "final_kind": "in-sample engineering replay", "contract": "Labels identical; probabilities within 1e-9 of the saved values.",
                       "note": "The fold check reloads each evaluated pipeline and reproduces the held-out output it produced. The final check reloads the refitted champion and reproduces its own recorded batch on data it was fitted on, so it shows the saved file works and says nothing about unseen records."},
            "diagnostics": {
                "near_duplicate": {"threshold": protocol["grouping"]["related_matter_controls"]["near_duplicate_similarity_threshold"],
                                   "held_out_cases_at_or_above": int(sum(f["n_at_or_above_threshold"] for f in near)), "highest_similarity": float(max(f["max"] for f in near)),
                                   "note": "Similarity (word and word-pair TF-IDF) of each held-out record to its nearest training record. Descriptive; no fold was changed."},
                "shared_metadata": {"title_values_shared": related["case_title"]["shared_values"], "cases_sharing_title": related["case_title"]["cases_sharing_a_value"],
                                    "cases_with_title_mate_in_other_fold": related["case_title"]["cases_with_a_mate_in_another_fold"],
                                    "name_values_shared": related["accused_name"]["shared_values"], "cases_sharing_name": related["accused_name"]["cases_sharing_a_value"],
                                    "cases_with_name_mate_in_other_fold": related["accused_name"]["cases_with_a_mate_in_another_fold"],
                                    "note": "Records that share a title or a party name with a record in another fold. These fields are noisy, were not used for grouping, and there is no docket number, so related matters cannot be identified reliably."},
                "token_level_groups": {"additional_merges": token["additional_merges_if_punctuation_were_ignored"], "groups_spanning_folds": token["word_token_groups_spanning_more_than_one_fold"],
                                       "note": "Groups that would merge if punctuation were ignored, which is closer to what a word model sees."},
                "decision_wording_among_strongest_terms": _decision_terms(cues),
            },
            "not_available": ["A court, time or related-matter holdout", "Calibrated probabilities", "Human validation of the source labels", "An untouched test set"],
        },
        "historical": historical,
        "leakage_lab": {
            "title": "Leakage and robustness lab",
            "lead": "A strong score does not show that facts drive an outcome. These are the controls already run, with what each one read as input and why the strongest score failed its validity gate.",
            "head_chars": head_chars, "tail_chars": tail_chars, "conditions": conditions,
            "gates_explained": [
                {"gate": "Numerical bar", "question": "Did the score clear the number set in advance?", "note": "A score, not a finding."},
                {"gate": "Data validity", "question": "Does the evaluation support the interpretation it was meant to support?", "note": "Judged separately, after the run, from the evidence about what the input contained."},
                {"gate": "Claim allowed", "question": "Are both gates passed?", "note": "Only when both pass may the claim be stated."},
            ],
            "contrast": "The text ladder above used longer order text from a wider High Court sample. The development benchmark uses short, phrase-masked summaries from one dataset. Neither is established facts-only evaluation, and their scores are different experiments.",
            "illustrations": ILLUSTRATIONS,
            "illustrations_note": "Illustrative paraphrases written to explain failure modes. They are not measured errors from a validated sample, and no source text is used.",
        },
    }
    doc["identity"]["experiments_id"] = experiments_id(doc)
    problems = public_problems(doc)
    if problems:
        raise ExperimentsError("the export is not public-safe: " + "; ".join(problems[:8]))
    return doc


def write_experiments(doc: dict, out_path) -> None:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(out)
