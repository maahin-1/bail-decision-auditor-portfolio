# Model card: the three fixed benchmark models

These are **engineering and evaluation exemplars for an offline research pipeline**, not deployed models. Nothing here scores arbitrary text, no model file is published, and no
command in the repository accepts a free-text case description.

## Intended use and out-of-scope use

- **Intended.** Compare three fixed configurations on one dataset with a recorded protocol, to demonstrate grouped cross-validation, train-only fitting, calibration reporting, checksummed
  persistence and replay.
- **Out of scope.** Advising on, or estimating the outcome of, any real or pending matter; ranking courts or judges; any claim that the facts of an order determine its outcome.

## The models

| ID | Model | Input | Notes |
|---|---|---|---|
| A | Training-majority constant | none | answers with the more common class of its own training folds and states that class's share as its probability |
| B | Word 1-2 gram TF-IDF + class-balanced logistic regression | masked fact summary | the project's existing lexical baseline |
| C | B plus a character 2-5 gram TF-IDF block | masked fact summary | one fixed configuration; no search |

No hyperparameter search was run. Every vectorizer is fitted inside the training folds only.

## Data and evaluation

Bail1200, 1,200 records, grouped five-fold stratified cross-validation (seed 2026), previously exposed data ([DATA_CARD.md](DATA_CARD.md)). The protocol
([`experiments/dev_cv_bail1200_v1/protocol.json`](../experiments/dev_cv_bail1200_v1/protocol.json)) was recorded before the run; its SHA-256 is `86beda6c5e8c30dfd74069afc3d2b09145a2744a68cb9ebdbbb3eb0bd22eedea`.
Run: `dev_cv_bail1200_v1-20261125T214926Z-86beda6c`. Environment: Python 3.13.14, scikit-learn 1.9.1, numpy 2.5.1, CPU only.

## Results (development estimates)

| Model | Mean fold macro-F1 | Spread across folds (sd) | Combined out-of-fold accuracy | Mean fold Brier | Mean fold log loss |
|---|---|---|---|---|---|
| A constant | 0.380 | 0.001 | 0.613 | 0.237 | 0.667 |
| B word | 0.750 | 0.025 | 0.760 | 0.188 | 0.561 |
| C word + character | 0.759 | 0.034 | 0.768 | 0.175 | 0.527 |

- **C is the provisional champion**, +0.0083 mean fold macro-F1 over B. That lead is smaller than C's own spread across folds (0.034) and was chosen on the same folds that score it, so **superiority is not established**.
  Spread across folds is variation, not a confidence interval.
- The constant model never says "denied": its denied precision is undefined and counted as zero by the scoring convention; its denied recall and F1 are zero.
- Probabilities are uncalibrated (no calibration was fitted).
- Timings are single-machine, CPU only: fit per fold about 0.002 s (A), 0.16 s (B), 1.16 s (C); final refit of C 2.41 s.
- These figures come from a run whose evidence bundle is private. The repository carries only the aggregate summary embedded in the dashboard snapshot, and the exporter recomputes every score from the saved
  predictions before writing it ([DEV_BENCHMARK.md](DEV_BENCHMARK.md)).

## Limitations

Agreement with a dataset's own annotation is not legal accuracy. The input is a short, phrase-masked summary that may still contain decision wording (216 of 1,200 do). There is no court, time or related-matter holdout and no
untouched test set. One dataset. A different scikit-learn version can change the fold assignment or fitted weights.

## What would change this

Human validation of the labels, an untouched holdout with its own pre-recorded gate, and a court- or time-based split. None of these has been done.
