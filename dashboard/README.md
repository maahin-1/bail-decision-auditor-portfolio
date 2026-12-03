# Bail Consistency Auditor dashboard

Read-only local app over saved audit results. No server accepts input; nothing here estimates what will happen in any matter.

Needs Node 20.11 or newer (the build config uses `import.meta.dirname`); tested on Node 24 and npm 11.

## Public clone: the committed aggregate-only snapshot (no private files)

    python scripts/install_public_snapshot.py   # from the repository root: verify, then install public_snapshot/data into dashboard/public/data
    cd dashboard && npm ci && npm run build
    cd .. && python scripts/serve_dashboard.py  # http://127.0.0.1:8770/#/case-study   (hash routes: /#/experiments, /#/experiments?view=lab, /#/larger)

The snapshot leaves out the per-record views (case lookup, order list) and says so on those pages. See `docs/PUBLIC_SNAPSHOT.md`.

## Maintainer: the full local research release (needs private inputs)

    python scripts/build_dashboard_data.py --experiments artifacts/experiments/experiments_public_v1.json   # refuses on any hash or generation mismatch
    cd dashboard && npm ci && npm run build
    python scripts/serve_dashboard.py

## Tests

    python -m pytest tests/dashboard                       # from the repository root
    cd dashboard && npx tsc --noEmit
    cd dashboard && npx vitest run --pool=forks --no-file-parallelism

The dashboard tests read the data folder named by `DASHBOARD_DATA_DIR`, or `dashboard/public/data` by default. Against the public snapshot, the tests that need per-record sections
(the lookup, the orders list, record references) are **skipped, and reported as skipped**; they run against a full local release. A single worker is used because the default
worker pool has stalled on some machines.
