# Development benchmark (Phase 2): one reproducible CPU workflow

**Status: development/CV on previously exposed data. This is an internal benchmark of agreement with the source's own annotation of the bail
outcome in Bail1200. It is not verified legal accuracy, not pending-case prediction, and not a new untouched test.** The recorded protocol is
[experiments/dev_cv_bail1200_v1/protocol.json](../experiments/dev_cv_bail1200_v1/protocol.json); it was committed before the code that runs it
and before any result existed (`git log -- experiments/dev_cv_bail1200_v1/protocol.json`). That ordering is shown by the private research history. A public repository
that starts from a single snapshot commit cannot show it through `git log`; there, the protocol's SHA-256
(`86beda6c5e8c30dfd74069afc3d2b09145a2744a68cb9ebdbbb3eb0bd22eedea`) is what ties the retained run to this file: it is recorded in the run's manifest, in the registry and in the dashboard snapshot.
A new `run` in a clone commits the protocol with the code, so its own ordering is again checkable.

This page states the method and the commands. It carries no scores: the numbers belong to a run and live in that run's private bundle
(`artifacts/experiments/...`, ignored by git). Do not compare them with the historical mixed-source .674 / .715 figures: those used a different
population (including 137 ILDC rows whose inferred bail target is now quarantined), one consumed 200-case test split, and a different
majority-baseline definition.

## What the workflow does

```
target-status table (validated mode) -> admit source-annotated Bail1200 only -> mask outcome phrases -> stable groups
  -> 5-fold stratified grouped CV of three fixed models -> metrics, timing, error analysis -> provisional champion
  -> final refit -> save fold pipelines + final pipeline (checksummed) -> reload and replay (two distinct checks) -> evidence bundle + registry
```

| Step | Contract | Code |
|---|---|---|
| Admission | `validated_rows` (provenance contract) then only `source_annotated` Bail1200. Quarantined ILDC rows, any adjudicated row (out of this phase's scope, counted) and any provisional AI status stay out. Counts are read from the table and recorded; none is hard-coded. | `modeling/devcv/data.py` |
| Input | `fact_summary` with outcome phrases masked. Masking removes known decision wording; it does **not** make the input facts-only (the dataset manifest counts summaries that still contain a decision word). | `modeling/prepare.py` |
| Groups | One group per identical normalized masked text; the group id is a content hash, so it is stable across runs and row order. Conflicting-label groups are reported, kept whole, and never relabelled. | `data.py` |
| Folds | `StratifiedGroupKFold(5, shuffle, seed 2026)` on rows sorted by (group_id, case_id). Zero group overlap and exactly one held-out fold per case are asserted. Training is defined as the complement of the held-out part, so the two parts partition the data by construction; there is no separate partition assertion (the frozen protocol lists one, but it is structural). Fold membership and its hash are recorded. | `folds.py` |
| Models | A: training-derived constant. B: the existing word 1-2 gram TF-IDF + class-balanced logistic regression. C: B plus a character 2-5 gram TF-IDF block. No search. | `models.py`, `modeling/baselines.py` |
| Train-only fits | Every vectorizer is fitted on the training part; after each fit a clone refitted on the training texts alone must have the same vocabulary and the same inverse document frequencies, and no held-out-only term may be in the vocabulary. | `models.py` |
| Metrics | Per fold, then combined out-of-fold: accuracy, macro-F1, per-class precision/recall/F1, confusion matrix, Brier, log loss, reliability bins (uncalibrated). Constant-baseline accuracy uses the training fold's majority class. Fold variation is min/max/sd (ddof=1) and is labelled as not a confidence interval. | `scoring.py` |
| Selection | Highest mean per-fold macro-F1; models within 0.005 of it tie and the simpler one wins (then lower log loss). The result is called the provisional champion and is optimistic to an unknown degree, because selection and evaluation share the folds. | `scoring.select_champion` |
| Persistence | Fitted scikit-learn pipelines as joblib files plus a sidecar with the dataset, preprocessing, fold and configuration hashes, code revision, environment, fitted parameters and target policy. The SHA-256 is checked before every load. | `artifacts.py` |
| Replay | Fold check: every evaluated fold pipeline reloads and reproduces the held-out predictions it made (labels identical, probabilities within 1e-9), also against the saved out-of-fold file. Final check: the final refit reloads and reproduces its own recorded batch. The final check is in-sample and is an engineering check, not evidence about unseen cases. | `workflow.verify_run` |
| Registry | `artifacts/experiments/registry.json`, one local file. No tracking server. | `artifacts.Registry` |

Related-matter and near-duplicate controls: identical normalized inputs are enforced as groups. Nothing identifies related orders reliably (the
data has no docket or case number; party names repeat), so two diagnostics are reported descriptively and never change a fold: the similarity of each
held-out case to its nearest training case, and how many cases share a case title or accused name with a case in another fold. The group key keeps punctuation, while a
word model sees only word tokens, so a token-level diagnostic counts how many groups would merge if punctuation were ignored and how many such groups span folds.
No time or court holdout is used.

## Commands

Install the tested CPU environment (no torch, no GPU) and run from the repository root:

```
python -m pip install -r requirements-benchmark-cpu.txt
python scripts/run_dev_benchmark.py run                       # protocol, table and raw table defaults; writes a new private run directory
python scripts/run_dev_benchmark.py verify --run-dir artifacts/experiments/dev_cv_bail1200_v1/<run_id>
python scripts/run_dev_benchmark.py inventory                 # historical runs: artifact available / summary only / missing
python -m pytest tests/modeling/test_devcv_*.py -q            # synthetic-fixture tests (no private data)
```

`run` refuses to start unless the protocol file is committed unchanged and the code matches the committed revision, so its results cannot precede its
recording and its recorded revision names the code that ran. `verify` works from the bundle's files: it checks the bundle manifest first and, if that fails,
opens no model file at all (a pickle can run code); it compares the manifest's hash with the copy kept in `registry.json` outside the bundle (a bundle whose
files, run manifest and bundle manifest were all rewritten together can only be caught by that outside copy); then it reloads each pipeline after its checksum
matches and reproduces the recorded batches. There is no command that scores arbitrary text.

Without the registry (none passed, and none found two levels above the run directory) `verify` still checks the bundle manifest against the files beside it and still
refuses to open any model file if that fails. That catches corruption and accidental edits, but not a coordinated rewrite of the directory, so its report then says the
registry anchor was not checked (`registry_anchor.checked: false`). A verification that matters should be run with the registry present.

## Public summary and the dashboard

`python scripts/export_experiments.py` reads the verified run (bundle manifest against files and against the registry copy, protocol hash, every pipeline reloaded and
replayed) and writes `artifacts/experiments/experiments_public_v1.json`. Before writing, it recomputes from the saved out-of-fold predictions, with scikit-learn and numpy,
and requires to match: pooled accuracy, macro-F1, Brier, log loss, confusion matrix, per-class precision/recall/F1/support and the ten reliability bins; per-fold accuracy,
macro-F1, Brier and log loss with their means, spread and range; and the majority-class baseline. It applies the recorded selection rule to the recomputed fold means and
requires the saved champion, tie set and ranking to agree, and counts the cohort and fold sizes again from the fold manifest. Timings, the environment record, masking counts
and the leakage diagnostics are copied from the verified bundle, not recomputed; timings are never copied by hand.

The document follows a typed allowlist (`ALLOWED` in `src/bail_auditor/dashboard/experiments.py`): every key at every depth is named, scalars must be scalars, and lists are
bounded, so a per-record list, an extra nested field or an object keyed by record id is refused wherever it appears. A content check then refuses record ids, keys that look
like ids or paths, machine paths, strings longer than any sentence the document carries, non-finite numbers and the dashboard's forbidden framing phrases. Nothing carries a
record id, text, per-record result, fitted model or private path. The dashboard build embeds it only when asked,
with `python scripts/build_dashboard_data.py --experiments artifacts/experiments/experiments_public_v1.json`, which re-checks the allowlist, the summary's own identity hash and
that it names the same text-ladder result the build shows. The identity hash detects an edit made after export; anyone can recompute it, so it is not a signature, and it
does not tie the summary to the registered run (the export does that). Four identities stay separate: the **application revision** (the git commit the page code was built
from, shown on the pages), the **analysis release id** (hash of the analysis inputs; unchanged by this), the **experiments id** (hash of the summary) and the dashboard data
**build id** (hash of the data file, which changes with either data identity but not with the application).

## The bundle (private)

`artifacts/experiments/dev_cv_bail1200_v1/<run_id>/` holds `run_manifest.json` (hashes, revision, environment), `dataset_manifest.json`,
`fold_manifest.csv`, `fold_summary.json`, `predictions_oof.parquet`, `metrics.json`, `selection.json`, `verification.json`, `error_analysis.{json,md}`,
`MODEL_CARD.md`, `REPRODUCE.txt`, `plots/`, `models/` (fold pipelines and the final refit), `eval_batches/` and `bundle_manifest.json`.
Evaluation batches contain case text; pipelines are pickles. **Keep the whole directory private**: do not commit, upload or share it. A pickle can run code
when loaded, so load a model only after its SHA-256 matches the run manifest, and never from an unverified source. A different scikit-learn version can change the fold
assignment or the fitted weights, so compare the hashes before comparing numbers.

## Historical runs

[experiments/historical_runs_v1.json](../experiments/historical_runs_v1.json) names each earlier run, the artifacts it should have left, and the documents
that state its figures. The inventory marks a run `artifact_available`, `partially_available`, `historical_summary_only` or `missing`. A figure enters it only
if it is read from a surviving artifact or quoted from a surviving document and verified verbatim; no missing metric is recomputed. The original InLegalBERT
fine-tuning and representation runs survive only as documented summaries.

## Limits

All records were seen in earlier work, so every number from this benchmark is a development estimate. Labels are the dataset's annotations, not verified
readings of the orders, and the source is one dataset with short summaries. Probabilities are uncalibrated. Timings are wall-clock on one machine.
