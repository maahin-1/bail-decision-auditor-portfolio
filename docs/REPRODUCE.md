# Reproducing the larger-data analysis

## Two paths: read this first

- **(a) Public clone, no private files.** Install `requirements-ci.txt` (the pinned CPU benchmark environment plus the other packages the tests import), run `python -m pytest -q`, run `python scripts/run_synthetic_demo.py` (invented data; the scores mean
  nothing about real orders), install the committed aggregate-only snapshot with `python scripts/install_public_snapshot.py`, then `cd dashboard && npm ci && npm run build` and
  `python scripts/serve_dashboard.py`. This path does **not** reproduce the real-data scores or the court comparison.
- **(b) The full research workflow (this document, below).** It starts from the public datasets, which you must obtain from their owners under their own terms
  (`docs/ATTRIBUTION.md`), and several steps need **readers** (a person or a model) and **private intermediate files** (the target-status table, order text caches, review sheets, the evidence
  bundle) that are not in the repository. Following it re-derives the analysis; it is not guaranteed to reproduce the published figures byte for byte, and the identities recorded in the
  snapshot (`meta.sources`) are hashes of inputs that a clone does not hold.

Everything below runs on public data (AWS Open Data, whose registry entry lists CC-BY-4.0, and the other datasets named in the attribution inventory). All outputs go under `artifacts/`,
`data/` or `reports/`, which are not in the repository. Run from the repository root with the virtual environment active
(see the README). Counts, not order text, are printed; sheets and caches contain order text and must not be shared.

Time and size: the metadata download is about 3.5 GB; each court's sample of PDFs is up to 8,000 files per court.

## 0. Original datasets, audit and post-hoc checks

Needed by step 7 (`artifacts/phase3`) and by the dashboard and report builders in step 8.

```bash
python scripts/download_data.py
python scripts/build_unified_dataset.py                      # -> data/processed/unified_cases.csv
python scripts/run_audit.py                                  # frozen Phase 3 audit -> artifacts/phase3/consistency_report.json
python scripts/run_posthoc_quality.py                        # label-error exclusion, BNS bound, Narcotics quantity
python scripts/run_posthoc_era.py                            # decision-era sensitivity
```

Run `python scripts/<name>.py --help` for options. `run_phase2.py` and `run_representations.py` produce the modelling
baselines and the representation tests that the reliability report lists; run them before step 8 as well.

## 1. Data

```bash
python scripts/fetch_aws_metadata.py --years 2020-2025      # metadata parquet -> data/raw/aws_hc/metadata
python scripts/build_bail_v2.py                              # case-type whitelist -> data/processed/aws_hc/bail_tier_a.parquet
python scripts/pilot_features.py --per-court 8000 --seed 20261020 --out artifacts/awsdata/features_v2.parquet
```

The last step downloads the sampled PDFs and stores structured fields only (sections, custody days, dates). The sample
reproduces the one used in the analysis except for the few orders whose PDF could not be fetched (1 to 6 per court).

## 2. Outcome-label check (model-read; needs a reader)

The sheets are blind and contain order text. The reader steps need a person or a model; the instructions are in
[reader-instructions.md](reader-instructions.md).

```bash
python scripts/handcheck_v2.py make --courts "Allahabad High Court" "High Court of Kerala" "High Court of Uttarakhand" \
    "Bombay High Court" "Gauhati High Court" "High Court of Himachal Pradesh" "High Court of Jharkhand" "Orissa High Court"
python scripts/wide_sheets_v2.py                             # 3,000-character endings for each sheet
# reader fills artifacts/awsdata/model_check_wide/labels_<court>.csv
python scripts/model_check_wide_v2.py score                  # bars: each class at least 90% of 60; overall Wilson bound at least 85%
python scripts/model_check_wide_v2.py sheets                 # spot-check sheets (second reader or owner)
python scripts/model_check_wide_v2.py spotscore-model        # second reader: "model-validated" or "not validated"
```

## 3. Bail type from the order text (Kerala, Himachal Pradesh)

```bash
python scripts/bailtype_v2.py validate A
python scripts/bailtype_v2.py validate B                     # both must reach 98% precision on the control courts
python scripts/bailtype_v2.py apply                          # -> artifacts/awsdata/retyped_bailtype.parquet
python scripts/validated_features_v2.py                      # three- and eight-court feature tables, rules A and B
```

## 4. Standardised comparisons

```bash
for r in A B; do
  python scripts/run_standardized_v2.py --features artifacts/awsdata/features_v2_validated3_rule$r.parquet \
      --out artifacts/awsdata/standardized_v2_validated3_rule$r --profile validated3
  python scripts/run_standardized_v2.py --features artifacts/awsdata/features_v2_validated8_rule$r.parquet \
      --out artifacts/awsdata/standardized_v2_validated8_rule$r --profile validated8
done
```

## 5. Selection check and the Jharkhand wording rule (need readers)

```bash
python scripts/selection_v2.py draw                          # samples of orders with no recorded outcome
# reader fills artifacts/awsdata/selection/labels_<court>.csv
python scripts/selection_v2.py opus                          # second-reader sheets
# second reader fills artifacts/awsdata/selection/opus_labels_<court>.csv
python scripts/selection_v2.py score                         # -> artifacts/awsdata/selection/selection.json

python scripts/jharkhand_bail_v2.py draw                     # 150 fresh orders with the wording "Bail"
# reader fills artifacts/awsdata/jharkhand_bail/labels.csv
python scripts/jharkhand_bail_v2.py opus
# second reader fills artifacts/awsdata/jharkhand_bail/opus_labels.csv
python scripts/jharkhand_bail_v2.py score                    # four fixed bars; "adopted": true or false

# only if the rule is adopted:
python scripts/jharkhand_features_v2.py                      # 8,000 Jharkhand orders, recorded plus rule-recovered
python scripts/validated4_features_v2.py
for r in A B; do
  python scripts/run_standardized_v2.py --features artifacts/awsdata/features_v2_validated4_rule$r.parquet \
      --out artifacts/awsdata/standardized_v2_validated4_rule$r --profile validated4 --with-rule
done
```

A fifth court (Rajasthan) was checked the same way and left out of the comparison because the offense-section filter changes its
grant rate by 14.6 points (see the README). Its scripts are `rajasthan_check_v2.py`, `bailtype_v2.py apply-rajasthan`,
`validated5_features_v2.py` and `ab_rajasthan_v2.py`.

## 5b. Current generation: corrected section reader ("parser2")

The sections above produce the earlier generation (original section reader). The dashboard's current generation rereads the
offence sections of every cached order with the fixed reader (first three pages) and reruns the comparisons on those tables.
The earlier files stay on disk as history. Needs the cached PDFs (`data/raw/aws_hc/pdf_sample`).

```bash
python scripts/resections_v2.py                              # four courts -> features_v2_validated4_parser2_rule{A,B}.parquet (2026-11-06)
python scripts/resections_all_v2.py                          # all other tables the dashboard uses (2026-11-11); never overwrites; an unreadable PDF keeps the earlier sections (fallback) and is counted
for r in A B; do
  python scripts/run_standardized_v2.py --features artifacts/awsdata/features_v2_validated4_parser2_rule$r.parquet \
      --out artifacts/awsdata/standardized_v2_validated4_parser2_rule$r --profile validated4 --with-rule
  python scripts/run_standardized_v2.py --features artifacts/awsdata/features_v2_validated8_parser2_rule$r.parquet \
      --out artifacts/awsdata/standardized_v2_validated8_parser2_rule$r --profile validated8
done
python scripts/sensitivity_v2.py --features artifacts/awsdata/features_v2_validated4_parser2_ruleB.parquet \
    --out artifacts/awsdata/sensitivity_v2_parser2           # the gap under the pre-fixed adjustments; names its features table by hash
```

The dashboard build refuses to run unless every one of these results reconciles with the features table it came from (see section 8).

## 5c. Current generation: extraction status and cancellation status ("parser2+status1")

The dashboard's current generation also records, for every order, what happened when its PDF was read and whether its heading shows a
bail-cancellation cue. Rules, the inclusion policy and the reasons are fixed in a dated private amendment (2026-11-12) written before
these passes ran; this section is the recipe.

```bash
python scripts/proceeding_status_v1.py     # ONE reread of the first three pages of every cached PDF (about 74,000, roughly 70 minutes with 6 workers).
                                           # Prints processed/total, elapsed time, failure count, rate and ETA after every 2,000 orders; checkpoints each chunk
                                           # under artifacts/awsdata/proceeding_status_v1_chunks, so rerunning the same command resumes. Never overwrites its output.
python scripts/features_status_v1.py       # attaches the status columns to every features table -> *_parser2_status1*.parquet, and writes features_status_v1.json
                                           # (per-court status counts; eligible counts under the earlier assumption, the primary population and the includes-unknown one)
for r in A B; do
  python scripts/run_standardized_v2.py --features artifacts/awsdata/features_v2_validated4_parser2_status1_rule$r.parquet \
      --out artifacts/awsdata/standardized_v2_validated4_parser2_status1_rule$r --profile validated4 --with-rule
  python scripts/run_standardized_v2.py --features artifacts/awsdata/features_v2_validated8_parser2_status1_rule$r.parquet \
      --out artifacts/awsdata/standardized_v2_validated8_parser2_status1_rule$r --profile validated8
done
python scripts/run_standardized_v2.py --features artifacts/awsdata/features_v2_validated4_parser2_status1_ruleB.parquet \
    --out artifacts/awsdata/standardized_v2_validated4_parser2_status1_includes_unknown_ruleB --profile validated4 --with-rule --policy includes_unknown
python scripts/sensitivity_v2.py --features artifacts/awsdata/features_v2_validated4_parser2_status1_ruleB.parquet \
    --out artifacts/awsdata/sensitivity_v2_parser2_status1
```

Extraction statuses (in order of precedence): `download_missing`, `pdf_unreadable`, `no_text`, `processing_error`, `readable_no_section`
(a result, not a failure) and `parsed`. Cancellation status is `true`, `false` or `unknown` with a stated basis; `false` means only "no cancellation cue detected" in the
heading of page 1 (a rule that no human has validated; its sensitivity is unmeasured), and `unknown` means the heading could not be read.
Proceedings other than cancellation are not detected. The primary population (`cancellation_screened`) keeps only `false`; the
`includes_unknown` reading is run beside it and is a different population, not an equivalent one. A features table without the status
column is refused unless a script is told it is historical (`--legacy-assumed-false`), and its result is then labelled as assumed.
Earlier tables and results are never edited. The two orders whose reread failed keep the earlier reader's sections, labelled as a fallback
(`section_parser = earlier`, `reread_status = reread_failed`).

### Target quarantine (ILDC)

```bash
python scripts/quarantine_ildc_v2.py       # data/processed/unified_cases.targets_v2.csv + artifacts/targets_v2.json (count differences); unified_cases.csv is not touched
```

ILDC's own label is kept as `source_label`; the loader's earlier inference (label 1 means bail granted) is kept as `inferred_bail_target`
and quarantined. Every entry point that builds model input (`build_model_frame`, `build_experiment_frame`, `run_phase2`) takes a REQUIRED
`mode`; there is no default. `validated` leaves quarantined rows out, labels from `bail_target`, records the counts removed (in the metrics file as
`target_policy`) and refuses a table without target status. `historical` reproduces an earlier run on the original table and is recorded as
not valid evidence. The command lines default to validated and read `unified_cases.targets_v2.csv` (`run_phase2.py --mode historical` and
`make_decision_data.py --historical` reproduce the earlier behaviour); a decision export carries a `.policy.json` that `run_decision_experiment.py`
checks (mode and the CSV's SHA-256) and refuses without, unless `--historical`. A test fails if any call in `src/` or `scripts/` omits `mode=`.
`run_representations.py` is outcome-blind (it reads no bail target) and is not affected by the quarantine. Any evaluation of those representations
that uses offence annotations still depends on how good those annotations are; the quarantine says nothing about them. Adjudications are applied with `apply_adjudications` under the
provenance contract `adjudication_provenance_v1` (`ingestion/target_status.py`), which keeps three things apart: the source's own
annotation (Bail1200), a provisional AI review, and a human-backed adjudication. Only the last can make a quarantined row usable.
A reviewer file needs, on every row, `reviewer_kind` = `human`, reviewer, date, basis, the protocol id and the protocol's SHA-256
(the frozen plan), the SHA-256 of the evidence read, and the contract version, and the call needs a separate attestation record
(an attester, role, date, statement, the file's content hash and the protocol hash). An AI candidate file (its own fields, such as
`reviewer_type`, `human_validated`, `candidate_binary_bail_target`) is refused, a model, unknown or missing reviewer kind is refused,
and `validated_rows` also refuses a table that says "adjudicated" without the provenance columns, which covers a hand-edited CSV and a
table from before this contract. Missing provenance is never read as human; `--historical` reproduces earlier behaviour explicitly and
is not valid evidence. **What this does not do:** metadata cannot prove that a person read an order. A name, a date and two hashes can
be typed by anyone or written by a script, and the attestation is a statement, not an authentication. The control keeps a model's output
and absent provenance off the human path and ties every adjudicated row to a named attester, a frozen protocol and a document hash so
an audit can ask that person and check the documents. All 137 ILDC rows remain quarantined; none is adjudicated.

## 6. Classifier ladder (negative result)

```bash
python scripts/build_model_text_v2.py                        # text windows for the sampled orders (contains order text)
python scripts/run_ladder_v2.py                              # -> artifacts/awsdata/ladder_v2.json (numerical_gate only; validity is assessed separately)
python scripts/assess_ladder_v2.py                           # verifies the committed assessments/ladder_v2_assessment_v1.json reproduces from the result
```

The result file is never edited. The assessment is a committed package (`assessments/`), so a clean checkout has it. It records
`numerical_gate`, `data_validity_gate` and `claim_allowed` and names `ladder_v2.json` by SHA-256; the dashboard build requires it and
refuses it for a different result. If the ladder is rerun and its result differs, the new result needs its own assessment version
(a new recipe function and package file), never an edit of the old one. `scripts/assess_ladder_v2.py --write` creates the package
from the result the first time and refuses to overwrite.

## 7. The owner's own checks (two sheets)

```bash
python scripts/owner_review_v2.py make                       # artifacts/owner_review/handcheck_sheet.csv and mismatch_review.csv
# fill human_label (granted / denied / unclear) and owner_verdict (label_ok / label_wrong / arguable)
python scripts/owner_review_v2.py score                      # counts only
python scripts/run_posthoc_agent_labels.py                   # audit without the agent-called wrong labels -> artifacts/phase3/posthoc_agent_labels.json
```

## 8. Dashboard, report and checks

The build publishes an immutable release folder (bundle, manifest and orders file; the folder name holds the release id and a hash of the
three files' contents) and then rewrites only `active.json`, which names the release to load and lists each file's SHA-256 and size. The
page fetches `active.json` fresh, reads only the files it names, refuses a file whose hash differs and keeps its build-identity checks
across the three files. Older release folders stay in place for rollback (delete them by hand when no longer needed). A hosted copy
should serve `data/releases/` with long-lived caching and `data/active.json` with no caching, as `scripts/serve_dashboard.py` does.

```bash
python scripts/build_dashboard_data.py                       # writes dashboard/public/data/releases/<release>-<content>/ (never rewritten) and the one mutable file, active.json;
                                                             # current profile: refuses to run if a Phase 3 or external artifact fails its hash check,
                                                             # if a required input is missing, or if the inputs are from different generations
                                                             # (a partial build needs --profile partial and is labelled as partial on every page)
cd dashboard && npm install && npm run build && npm test && cd ..       # run vitest from PowerShell on Windows: see the note below
python scripts/build_report.py
python scripts/framing_review.py                             # re-runs the mechanical framing checks
python scripts/disclosure_report.py                         # what bundle.json and orders.json disclose together (aggregate counts)
python scripts/serve_dashboard.py                            # http://127.0.0.1:8770/ , read-only
# accessibility (axe-core on every page in dashboard/src/routes.ts, 1440, 375 and 320 px, details shut and open): see the header of scripts/axe_check.cjs
# keyboard-only walk and accessibility-tree read (not a screen reader): see scripts/keyboard_check.cjs; what was and was not checked is in docs/ACCESSIBILITY.md
pytest
```

Known environment behaviour (unresolved). On the Windows development machine, `vitest run` fails in the Git Bash shell used by the coding agent's Bash tool
with "Vitest failed to find the runner" / "Cannot read properties of undefined (reading 'config')", on every test file including unchanged ones and with
the day's uncommitted changes set aside. The same command passes from PowerShell (88 tests on 2026-11-14), so PowerShell is the verified invocation. The cause was
not investigated; node_modules was unchanged. Treat a Bash-only failure with that message as this issue, not as a test failure.

The pre-registered rules, bars and dates for each step above are in the dated spec amendments, which are kept in the
project owner's private notes and are summarised in the README.

## 9. Human-review tooling (tooling only; no label is filled by it)

```bash
python scripts/review_tool.py freeze review_plans/proceeding_type_v1.json --date <YYYY-MM-DD> --out artifacts/review/proceeding_type_v1/plan.frozen.json
python scripts/build_review_frame.py                                                          # the sampling frame and its coverage manifest (below)
python scripts/review_tool.py draw artifacts/review/proceeding_type_v1/plan.frozen.json --frame artifacts/review/frames/review_frame_four_court_v2/frame.parquet \
       --frame-manifest artifacts/review/frames/review_frame_four_court_v2/manifest.json [--bind-column <reference column>]
python scripts/review_tool.py sheet artifacts/review/proceeding_type_v1/plan.frozen.json     # needs `path` and `document_ref` in the sample (private)
python scripts/review_tool.py ledger artifacts/review/proceeding_type_v1/plan.frozen.json    # which drawn orders are usable; reserves activated
python scripts/review_tool.py validate artifacts/review/proceeding_type_v1/sheet_R1.csv --require-human --require-complete
python scripts/review_tool.py score artifacts/review/proceeding_type_v1/sheet_R1.csv --frame <frame.parquet> --frame-manifest <manifest.json> --screen-column cancellation_status --ontology proposed_v1
python scripts/review_tool.py score artifacts/review/proceeding_type_v1/sheet_R1.csv --frame <frame.parquet> --frame-manifest <manifest.json> --field bail_type --reference-column bail_type   # same label space only
```

**Review frame and its coverage (corrected).** The first review frame was the eight-court features table (58,427 orders). The headline
(22,478 orders) is built from the four-court table (31,970 source orders), and the two tables hold different Jharkhand orders: 7,489
four-court orders, 4,752 of them headline-eligible, were not in the review frame, so a sample from it could not have spoken for the
headline. The review target is now declared: the sampling universe is every order of the four-court source table (cue-positive,
cue-negative and unknown), with membership flags `in_source_population` and `in_headline` (recomputed from the table under the
inclusion policy, not copied) and comparison flags such as `in_eight_court_earlier_frame`. `build_review_frame.py` writes `frame.parquet`
and `manifest.json` under `artifacts/review/frames/` (refusing to overwrite). Contract `review_frame_v2` (the first version, v1, hashed the
measurements only, so a flipped `in_headline` or exclusion reason passed; its files stay as history and are refused for new work): the
manifest's `bound_content` hash covers the measurements, the membership flags (`in_source_population`, `in_headline`, `in_<comparison>`)
and the sampling-exclusion reason; the manifest has its own digest over every field, so an edited manifest is refused; every count it
states (membership, status, strata, exclusions, comparison) is recomputed from the frame at verification; and the flags are checked for
internal consistency. It also records the identity hash, the policy and the anti-joins, keeps orders whose files cannot be read in the
frame with a `sampling_exclusion_reason` and their population count, and compares the recomputed population with the recorded one,
reporting any difference. The eight-court diagnostic set is not a target of this review; any claim is limited to the four courts. The
counts above are recomputed by the script each time and are not acceptance values in the code.

**Sampling contract `hash_rank_v1` with `sample_report_v2` and `frame_binding_v2`.** The draw depends on the set of order identities and
the plan, not on row order: each order gets the rank key SHA-256 of algorithm, seed, stratum and `order_uid`, and a stratum takes the
first primaries then the reserves by that key (a simple random sample within a stratum, an independent deterministic stream per
stratum). The sample is bound to the frame's content over a declared schema: the identity, the strata columns, the measurements a scorer
compares against, the membership and exclusion fields, any `in_*` column and any `--bind-column`. A column outside the schema (a path)
is not bound and is not used for scoring. The report records the algorithm, seed, plan hash, that binding, stratum sizes, wanted and
actual primary and reserve counts, shortages, inclusion probabilities and a hash of the selected orders; `sample_id` hashes all of it
and `verify_report` re-derives it. A frame whose bound content differs from the one drawn from (same `order_uid`s, a changed strata,
measurement or flag value) is refused, as is a frame that now carries a schema column the sample was not bound to. Earlier samples are
not redrawn; a v1 report is refused for new work. The report is the root of the hash chain: the chain detects an inconsistent or
partly edited artifact, not a coordinated rewrite of every file at once.

**Scoring contract.** Sheets and keys carry the draw's `sample_id` (item ids include it), so a sheet from another draw never joins. `ledger`
(`effective_sample_ledger_v2`) records each drawn order as a usable primary, an unusable primary, an activated reserve, an unused reserve
or an unusable reserve, with its stratum and rank, the replacement links and the active set. Every consumer (scoring, the AI
diagnostic, agreement, the dispute queue) validates the ledger against the draw's report: roles, replacement links, the active set and
every cached count are re-derived from the item records and the draw, and a contradiction (an unused reserve appended to `active`, a
role or link that the draw order does not imply, an edited count) is refused; the cached figures are never used. A scoring reference
comes from `sampling.bound_series`, which re-verifies the frame (and its manifest) against the draw at scoring time. Only active items
are scored, a labelled reserve that was never activated is not, duplicates in the sheet, key or reference are refused, and joins are
validated one to one; agreement and the dispute queue go through the same validation, so a duplicated reader row, a sheet from another
generation or an inactive item cannot enter them. A proceeding-type label is never compared raw with the screen's
true/false/unknown: an explicit, versioned ontology (`proposed_v1`, proposed by the project and not approved by a reviewer) maps
proceeding types to a cancellation question and a scope question, and four quantities are reported apart: cancellation misses among
retained orders, out-of-scope proceedings among retained orders (cancellations and others, separately), the screen's cancellation
sensitivity (undefined, not 100%, when the sample holds no confirmed cancellation) and its precision. Unknown screen states and
undetermined or multiple-result labels are preserved. The figures are counts of a stratified sample with unequal inclusion
probabilities: only per-stratum intervals are given, nothing is pooled (the generic scorer's pooled figures are counts and unweighted
sample proportions with no interval, and agreement carries none), and no weighted population estimator exists until a reviewer
approves a design. `--mode ai-diagnostic` reports counts and agreement for a model-read sheet and can never satisfy a human gate.

**Majority baseline (future experiments).** The Phase 2 baseline now chooses its constant class from the TRAINING labels and scores that
fixed predictor on the test labels (`modeling/metrics.py`: `train_majority_class`, `constant_accuracy`; `summarize` requires the class).
The earlier definition, the larger class share of the evaluation labels, is an oracle that cannot fall below 0.5; it is kept as
`majority_accuracy` for reproducing reported numbers and is written beside the new one, labelled historical. No earlier result file is edited.

The plan templates in `review_plans/` are not frozen: sample sizes, margins, pass and abstain rules and the approver are left empty on purpose
and `freeze` refuses until a legal or domain reviewer has set them. A frozen plan is hashed; a drawn sample records the hash; an edited plan
is refused. Sheets are blinded (opaque item ids, no model or rule label); the key that links items to orders, strata and the plan lives in a
separate private file. A model-read row can never be counted as human, and a sheet that is incomplete or not human-read leaves the claims
that depend on it blocked. Disagreements between two reviewers go to adjudication, which needs the adjudicator, date and basis. Orders are
identified by `order_uid` (a hash of case number, decision date and bench; private, never published), not by the audit frame's sequential
`case_id`, which shifts whenever orders are added. Sheets carry order text: they live under `artifacts/review/` (gitignored) and are never shared.

Proceeding-type review: what the sample can and cannot estimate. The plan (`review_plans/proceeding_type_v1.json`) is unfrozen and every label
is blank until a legal or domain reviewer approves it; it will not freeze until the categories and their evidence (including mixed or ambiguous
orders), the allocation and subgroup coverage, the adjudication procedure and the weighting are set, besides sizes, margins, pass and abstain
rules and the approver. Two quantities are reported separately, each with an interval. (1) Cue-negative sampling estimates how many retained
orders contain a missed proceeding. (2) The rule's sensitivity is a different quantity: it needs the true proceeding type across all strata
(missed cancellations among cue-negative orders and true cancellations among cue-positive orders), weighted back to the stratum sizes by the
reviewer-approved design. Unknown-status orders are their own stratum. Until then no rate from this review exists.

Build status. The five local commits of the parser2+status1 milestone (extraction statuses, ILDC quarantine, immutable releases, review tooling,
assessment package) are a dependent sequence that was tested together as one tree; individual commits are not established as passing alone.

Existing review keys. The earlier AWS label checks (`artifacts/awsdata/handcheck*/key_*.csv`, `model_check*`) keep only `item_id` and the mapped label:
they carry no order identity at all, so they are scored by item id within their own sheet and cannot be joined to any order, by `case_id` or `order_uid`.
Nothing may be joined to them, and no link is inferred: they stay as historical evidence of those checks, with that limitation, and cannot support any
order-level reconciliation. The owner-review sheets are keyed by the Bail1200 `case_id` (a source id, not a row position). For any other
annotation keyed by a sequential audit-frame id (`awshc_000123`), `identity.migrate_legacy_ids` re-keys it to `order_uid` only when given the
`table_fingerprint` of the exact table the ids were numbered from; a review with no recorded fingerprint, or against a table that has since
changed, is refused rather than joined to different orders.

## 10. Development benchmark (Phase 2)

The offline CPU workflow (grouped CV of three fixed models, a provisional champion, saved fold and final pipelines, reload and replay, a private
evidence bundle) is described in [DEV_BENCHMARK.md](DEV_BENCHMARK.md). It is a development/CV benchmark of agreement with the source annotation on
previously exposed data, and its numbers are not comparable with the historical mixed-source .674 / .715 figures.

To show it in the dashboard: `python scripts/export_experiments.py` (verifies the saved run and writes an allowlisted aggregate summary), then
`python scripts/build_dashboard_data.py --experiments artifacts/experiments/experiments_public_v1.json` and rebuild the app. The experiments summary has its own identity;
the analysis release id is unchanged by it.
