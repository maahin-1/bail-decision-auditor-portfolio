# Historical evidence: what survives, where it came from, and what it can and cannot show

The development benchmark (see [DEV_BENCHMARK.md](DEV_BENCHMARK.md)) is the project's current, reproducible model comparison. Four earlier
experiments came before it. This note records what is known about each, with only the short excerpts the dashboard's historical page relies
on. It exists so that a reader of this repository can check every historical figure shown on that page against a source that is in the repository.

**Provenance.** The excerpts below are quoted from the project's own planning and requirements documents, which live in the private research
repository and are not published here. Each excerpt is reproduced verbatim (the exporter and `python scripts/run_dev_benchmark.py inventory`
check that every quote below appears in this file character for character). The original result files of the first two experiments are absent
from the research tree today. Their figures therefore survive only as the written summaries below. Nothing was recomputed, reconstructed or
re-estimated, and no original artifact was recreated.

**Never one leaderboard.** The four experiments did not share one population or one split, and each is described on its own terms here:

- **Experiments 1 and 3** (sections 1 and 3) report a 200-case test split. The project's earlier experiments used a mixed 1,337-row table (the 1,200 Bail1200
  summaries plus 137 ILDC rows whose inferred bail target is now quarantined; see [DATA_CARD.md](DATA_CARD.md)). Experiment 1's own written gate (macro-F1 of at least 0.700) was
  applied to its test split, and that split is consumed. This note does not record how the 200 cases were chosen, or that the two experiments used the same 200.
- **Experiment 2** (section 2) is an outcome-blind grouping check. This note records no test split for it, and none is assumed.
- **Experiment 4** (section 4) used the wider High Court sample, not the 1,337-row table, and not a 200-case split. Its held-out size and grant rate are read
  from its own result file, which is in the private research tree.

The development benchmark uses the 1,200 source-annotated Bail1200 summaries only, grouped five-fold cross-validation, and a different majority-baseline
definition. None of the numbers below may be placed beside the benchmark's numbers, and the four historical experiments may not be placed beside each other.

## 1. InLegalBERT fine-tuning versus TF-IDF + logistic regression (6 October 2026)

- **Task.** Predict the dataset's recorded outcome (granted or denied) from a masked fact summary, on a 200-case test split, averaged over 3 seeds.
- **Original artifacts** (`artifacts/phase2/metrics.json`, `splits.csv`, `embedding_index.csv`): **absent**. Status: *historical summary only*.
- **Gate set in advance.** Mean test macro-F1 of at least 0.700 (see excerpt 1b). It was not met, and no fine-tuned embeddings were produced.

Excerpt 1a (project technical requirements document):

```text
mean test macro-F1 was 0.674 against 0.715 for TF-IDF + logistic regression on the same split
```

Excerpt 1b (the phase's written plan, results section):

```text
Mean test macro-F1 over the 3 seeds: 0.674 (required >= 0.700).
```

*Metric meaning.* Macro-F1 is the unweighted mean of the denied-class and granted-class F1. The 0.715 baseline is this experiment's own TF-IDF model on this
experiment's split. It is a different experiment from the lexical arm in section 3 (about 0.695) and from the benchmark's models.

## 2. Outcome-blind representation lift (6 October 2026)

- **Task.** Does an embedding group cases by offence-section structure, measured as a lift over chance against a bar of 2.0. This is a grouping-structure
  check, not a classification result.
- **Original artifacts** (`artifacts/phase2b`): **absent**. Status: *historical summary only*.

Excerpt 2a (the phase's written plan, results table row):

```text
Base InLegalBERT (mean-pooled) | 0.6633 | 0.3461 | 1.917 | No
```

Excerpt 2b (same table):

```text
TF-IDF + SVD (256) | 0.6565 | 0.3461 | 1.897 | No
```

*Metric meaning.* The first two numbers are an observed value and its chance level, and their ratio is the lift (0.6633 / 0.3461 = 1.917); the last column says whether the bar was met. Neither
representation reached the bar of 2.0, so the audit uses simple rule-based groups. The third quoted source for this experiment is the project write-up
([WRITEUP.md](WRITEUP.md)), which is published: it states "lift 1.917 and 1.897 against a bar of 2.0".

## 3. Decision model experiment (17 October 2026)

- **Task.** Bail outcome with Brier score, macro-F1 and accuracy on a 200-case test split, comparing a Platt-calibrated TF-IDF baseline with a fine-tuned
  Laya model recalibrated on validation data.
- **Original artifact** (`artifacts/decision_experiment/decision_experiment.json`): **present in the research tree**. The dashboard's figures are read
  from it at declared key paths (`arms/<arm>/<form>/brier`, `macro_f1`, `accuracy`). The training run itself is not rerun.
- **Result.** The larger model did not improve on the lexical baseline.

*Comparability.* The lexical arm here (Platt-calibrated, macro-F1 about .695) is a different experimental context from the .715 TF-IDF figure in section 1.
Do not treat them as one series.

## 4. Head, tail and structured text ladder on the larger data (October 2026)

- **Task.** Bail outcome on the wider High Court sample, with four inputs: court only, structured fields, the start of the order text plus the structured
  fields, and the end of the order as a deliberate outcome-bearing control.
- **Original artifact** (`artifacts/awsdata/ladder_v2.json`): **present in the research tree**. Figures are read from it at declared key paths
  (`models/<condition>/macro_f1`, `test_grant_rate`). The versioned validity assessment is committed in [`assessments/`](../assessments/ladder_v2_assessment_v1.json).
- **Result.** The numerical bar was met, but the evaluation is judged not valid evidence: the end of an order states its outcome, and the start still
  carries decision wording. The claim is not allowed.

## What this note does not do

It does not add any result, it does not make any of these figures comparable with the benchmark, and it does not certify that the original runs were
sound. It records how the figures on the historical page can be traced.
