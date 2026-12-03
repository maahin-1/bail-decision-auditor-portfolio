# Bail Decision Pattern & Consistency Auditor

**An offline ML research portfolio on decided Indian bail orders.** It is a technical case study of how noisy court records were turned into a reproducible legal-NLP evaluation:
what was measured, which claims failed their own checks, and what none of it shows. It does not give legal advice, does not predict outcomes for real or pending cases,
and has no tool that scores a described situation.

## What is here

| | |
|---|---|
| **Technical case study** | A five-section walk-through (problem and scope; data and pipeline; experiments; findings and decisions; reproduction) inside the dashboard: `/#/case-study` |
| **Development benchmark** | Three fixed CPU models compared on 1,200 source-annotated Bail1200 summaries, with grouped five-fold cross-validation, a protocol recorded before the run, checksummed persistence and replay: `/#/experiments` |
| **Key descriptive finding** | On 22,478 eligible orders from four High Courts, after matching on offence type and bail type, the highest and lowest court's grant rates differ by **about 11.0 percentage points** (conditional sampling interval 9.3 to 12.5; a *separate* range of 7.2 to 24.6 across pre-fixed alternative adjustments). Descriptive only: not evidence of bias, and not a statement that the cases had equal facts: `/#/larger` |
| **A blocked result** | A text classifier cleared its numerical bar, but the end of an order states its outcome and the start still carries decision wording, so the claim is **not allowed**: `/#/experiments?view=lab` |

Three populations are used and kept apart everywhere: the **original audit** (a 1,337-row table, historical), the **four-court comparison** (22,478 orders, descriptive; an eight-court view is diagnostic and not comparable)
and the **new benchmark** (1,200 records in 1,198 groups; 137 ILDC rows excluded as unusable targets). Their numbers are never merged.

## The benchmark in one table (development estimates on previously exposed data)

| Model | Mean fold macro-F1 | Spread across folds | Combined out-of-fold accuracy |
|---|---|---|---|
| A. training-majority constant | 0.380 | 0.001 | 0.613 |
| B. word TF-IDF + logistic regression | 0.750 | 0.025 | 0.760 |
| C. word + character TF-IDF + logistic regression | 0.759 | 0.034 | 0.768 |

C is the **provisional** champion by a recorded rule. Its +0.0083 lead over B is smaller than its own fold-to-fold spread and was chosen on the same folds that score it, so **superiority is not established**.
These measure agreement with a dataset's own annotation, not legal accuracy. Probabilities are uncalibrated. Full card: [docs/MODEL_CARD.md](docs/MODEL_CARD.md).

## Try it (no private files needed)

```bash
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -r requirements-ci.txt         # pinned CPU environment (no torch, no GPU)
python scripts/install_public_snapshot.py            # verify, then install the committed aggregate-only dashboard data
cd dashboard && npm ci && npm run build && cd ..
python scripts/serve_dashboard.py                    # open http://127.0.0.1:8770/#/case-study
```

Pages use hash routes (`/#/case-study`, `/#/experiments`, `/#/experiments?view=lab`, `/#/larger`); a plain `/case-study` is a 404 on a static server.
The dashboard you see is the **public snapshot**: aggregate figures measured on the project's real data, with per-record views (case lookup, order list) left out and clearly marked as omitted. Its only invented text is five labelled illustrative examples. See [docs/PUBLIC_SNAPSHOT.md](docs/PUBLIC_SNAPSHOT.md).

**A synthetic engineering example** (invented data; the scores mean nothing about real orders):

```bash
python scripts/run_synthetic_demo.py                 # train, evaluate, save, reload and replay three fixed models on an invented table
python -m pytest -q                                  # tests use invented fixtures; those needing private data are skipped or absent
```

## Two reproduction paths

- **(a) Public clone.** Install, run the tests, run the synthetic workflow, build and open the dashboard from the committed snapshot. This **does not reproduce the real-data scores**: the target-status table, the
  fitted models, the predictions and the larger-data inputs are private or must be downloaded and re-derived.
- **(b) Full research workflow.** Needs the unified case table (rebuilt from the public datasets with `scripts/download_data.py`), the larger-data files, human or model readers for the label checks, and the
  private evidence bundle. The steps and what each needs are in [docs/REPRODUCE.md](docs/REPRODUCE.md) and [docs/DEV_BENCHMARK.md](docs/DEV_BENCHMARK.md). Datasets must be obtained from their owners under their own
  terms ([docs/ATTRIBUTION.md](docs/ATTRIBUTION.md)).

Architecture and pipeline: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Data and model cards: [docs/DATA_CARD.md](docs/DATA_CARD.md), [docs/MODEL_CARD.md](docs/MODEL_CARD.md).
There is no installable package: the code is imported from `src/` (`pytest.ini` sets `pythonpath = src`; the scripts add it themselves).

## What is measured, and what is not

| Measured | Not measured or not established |
|---|---|
| Agreement of three fixed models with a dataset's annotation, with grouped cross-validation | Legal accuracy; any pending-matter prediction |
| A descriptive four-court grant-rate gap, with two kinds of uncertainty kept separate | Why courts differ; bias; equal facts across cases |
| That a high text-classifier score failed its validity gate | A facts-only model (masking does not make the input facts-only) |
| That saved pipelines reload and replay their recorded outputs | Performance on new, untouched data; a court, time or related-matter holdout |
| | Human-validated labels (none; labels are source annotations or model-read samples); ILDC adjudication |
| | Superiority of model C over B |
| | Screen-reader, forced-colours or usability testing (automated axe and scripted keyboard checks only) |

## Contribution and AI-assistance disclosure

The repository owner set the question, the scope, the constraints and the acceptance decisions. An AI coding assistant (Claude) wrote and reviewed much of the code, tests and documentation, and separate AI agents
reviewed it; that is not a substitute for human review. This disclosure does not divide the work between them. Details and the third-party inventory: [docs/ATTRIBUTION.md](docs/ATTRIBUTION.md).

## Layout

`src/bail_auditor/` (library), `scripts/` (commands), `tests/`, `dashboard/` (React + TypeScript), `public_snapshot/` (committed aggregate-only data), `experiments/` (protocol, historical spec),
`assessments/`, `review_plans/`, `docs/`. Licence: [LICENSE](LICENSE) (source code only; see [docs/ATTRIBUTION.md](docs/ATTRIBUTION.md) for data and models).

More: [docs/LARGER_DATA_FINDINGS.md](docs/LARGER_DATA_FINDINGS.md) (the detailed larger-data narrative and its limits) · [docs/WRITEUP.md](docs/WRITEUP.md) · [docs/HISTORICAL_EVIDENCE.md](docs/HISTORICAL_EVIDENCE.md) ·
[docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md) · [docs/framing-review.md](docs/framing-review.md).
