# Architecture and pipeline

A compact map of how the pieces fit. Detail lives in the linked documents and in the code.

```
                 public datasets (not in this repository)
        Bail1200 summaries            High Court orders (AWS Open Data)         ILDC rows (quarantined)
              |                                  |                                       |
              v                                  v                                       v
   scripts/download_data.py          scripts/fetch_aws_metadata.py + readers      target status: never a label
              |                                  |                                       |
              +----------------+-----------------+---------------------------------------+
                               v
              versioned readers: sections, bail type, cancellation status, outcome from source or a recorded rule
                               |
              +----------------+---------------------------------+
              v                                                  v
  development benchmark (CPU)                         descriptive court comparison (counts, not a model)
  src/bail_auditor/modeling/devcv/                    src/bail_auditor/awsdata/, audit/
  grouped 5-fold CV of 3 fixed models                 standardised rates, intervals, sensitivity, gates
  private evidence bundle + registry
              |                                                  |
   scripts/export_experiments.py                                 |
   (verify, recompute, allowlist)                                |
              +------------------------+-------------------------+
                                       v
                 scripts/build_dashboard_data.py  ->  immutable release (bundle, manifest, orders)   [private, full]
                                       |
                 scripts/build_public_snapshot.py ->  public_snapshot/data  (aggregate-only; schema + content checks)
                                       |
                 scripts/install_public_snapshot.py -> dashboard/public/data -> npm run build -> scripts/serve_dashboard.py
```

## The pieces

| Part | Where | What it guarantees |
|---|---|---|
| Ingestion | `src/bail_auditor/ingestion/`, `scripts/download_data.py` | one schema; every row carries a **target status** (source annotation, adjudicated, or quarantined); an inferred label never reaches a model |
| Benchmark | `src/bail_auditor/modeling/devcv/` | protocol recorded before the run; stable groups; grouped folds; train-only fits; checksummed persistence; replay from files ([DEV_BENCHMARK.md](DEV_BENCHMARK.md)) |
| Court comparison | `src/bail_auditor/awsdata/`, `audit/` | thresholds fixed in advance; gates kept apart (numerical bar, data validity, claim allowed); unfavourable results reported ([LARGER_DATA_FINDINGS.md](LARGER_DATA_FINDINGS.md)) |
| Evidence export | `src/bail_auditor/dashboard/experiments.py` | the benchmark's aggregates are recomputed from saved predictions and written under a typed allowlist; refuses mismatched evidence |
| Dashboard data | `src/bail_auditor/dashboard/` | immutable, content-addressed releases; the page verifies each file's hash; refuses files from different builds |
| Public snapshot | `src/bail_auditor/dashboard/public_snapshot.py` | removes per-record material and holds the rest to a key-path schema and content rules ([PUBLIC_SNAPSHOT.md](PUBLIC_SNAPSHOT.md)) |
| Dashboard | `dashboard/` (React, TypeScript, Vite) | read-only; no free-text input; no external links in the public build; hash routes; automated accessibility and keyboard checks ([ACCESSIBILITY.md](ACCESSIBILITY.md)) |

## Identities (kept apart on purpose)

Application revision (the page code), analysis release id (the measurement's inputs), experiments id (the benchmark summary), snapshot id (the public aggregate snapshot) and data build id (the file served).
A change to one does not silently change another; see [PUBLIC_SNAPSHOT.md](PUBLIC_SNAPSHOT.md).
