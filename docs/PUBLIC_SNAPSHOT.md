# The public dashboard snapshot

A clone of this repository can open the dashboard without any private file. It does so from `public_snapshot/data/`, a small, committed,
**aggregate-only** release (about 170 kB) derived from the project's full local research release. This page says what is in it, what was removed, how it
is checked, and how its identities relate to the rest of the project.

## What it is

- Every figure in the snapshot was **measured on the project's real data by the original pipeline**: court-level grant rates, the benchmark scores,
  the reliability and external-check results, the text-ladder gates. The only invented text is the five illustrative examples in the "illustrations" block, each labelled as an illustrative paraphrase, not an order. Nothing was substituted for a removed section.
- It is **not** the research release. The research release is built from private inputs (the unified case table, the larger-data parquet files, the
  orders metadata) and holds per-record material that is not published. The snapshot is derived from it by a fixed transformation
  (`src/bail_auditor/dashboard/public_snapshot.py`), run by the maintainer with `python scripts/build_public_snapshot.py`.

## What was removed

| Removed | Why |
|---|---|
| The case-by-case **lookup** (one entry per Bail1200 record: record id, outcome, year) | per-record |
| The **orders** file (a row per decided order, with a link to its public document) | per-record, and links |
| The **record references** under each region's and finding's figure (record id, court, group, year) | per-record |

Counts, rates, intervals, charts and the benchmark are kept. A region page says that its list of decided cases was removed. The pages that depended on removed sections say so ("This page is not part of this build") and
show no substitute. The "Cases like this" page is kept: it reads aggregate cells (court, offence group, bail type, with at least 30 orders), and its link to the
list of orders is hidden because that list is not in the snapshot.

## How it is checked

1. The source release must verify first (every file against the hash in its `active.json`).
2. The derived bundle must match a committed **key-path schema** (`public_snapshot_schema_v1.json`). A key that is not listed is refused wherever it sits; only three positions
   may carry data-dependent keys (the comparison-cell labels, the court names in the gap variants, the source-file names), and those keys must look like labels.
3. A **content check** refuses record ids, case-number-like strings, links, machine paths, e-mail addresses, forbidden keys (case id, link, text, judge, accused name, and so on),
   over-long strings (anything that could be source text), lists longer than 120 items (so a number per record cannot pass), non-finite numbers and the same patterns in keys, and applies the dashboard's own forbidden framing phrases.
4. The published folder must hold only the active release and its two listed files; the manifest gets the same content check as the bundle.
5. It is published through the project's **immutable release** mechanism: a content-addressed folder, a manifest and an `active.json` that records each file's SHA-256.
   The page verifies every file against that hash before drawing anything.

`python scripts/build_public_snapshot.py --verify` re-runs steps 2 to 5 on the committed snapshot. The test suite does the same
(`tests/dashboard/test_public_snapshot.py`), and also proves that planted record ids, links, paths and extra keys are refused.

## Limits

- **Small cells.** The snapshot keeps aggregate cells of any size, including a few of one or two records (for example an offence-and-bail-type group with two decided cases). The data are a public
  dataset and no record id, name or link is present, but a reader who also holds the public file could match such a cell to its records. There is no minimum-cell rule and no confidentiality guarantee.
- **Not verified by a second pass.** The checks are automated and one reviewer read the result; nobody has proved that no identifying detail remains.

## Identities

| Identity | What it names | Where |
|---|---|---|
| **Analysis release id** | the hash of the inputs of the original measurement; the snapshot keeps it, because the figures are those measurements | `meta.release.id` |
| **Snapshot id** | a hash of the snapshot's own content, and the build it was derived from | `meta.public_snapshot` |
| **Experiments id** | a hash of the benchmark summary embedded in it | `meta.evidence.experiments` |
| **Data build id** | a hash of the data file as served | `manifest.json` |
| **Application revision** | the git commit the page code was built from | shown on the experiments and case-study pages |

`meta.sources` lists the SHA-256 of each **private input** of the original release. They identify those inputs; this repository does not contain them and
cannot rebuild the snapshot from them. Treat them as a record, not as something a clone can reproduce.

## Install and open it

```
python -m pip install -r requirements-ci.txt       # once; pinned CPU environment
python scripts/install_public_snapshot.py          # verify a staged copy, then activate it in dashboard/public/data
cd dashboard
npm ci
npm run build
cd ..
python scripts/serve_dashboard.py                  # http://127.0.0.1:8770/#/case-study
```

Pages use hash routes: `/#/case-study`, `/#/experiments`, `/#/experiments?view=lab`, `/#/larger`. A plain `/case-study` returns 404 on a static file server.
The installer refuses to replace a different active release already in the target, so a maintainer's local research release is never overwritten by accident. It verifies a staged copy, moves that verified release folder into place, re-checks the placed bytes against the pointer, and only then replaces `active.json`; a release folder that already exists is never rewritten.
