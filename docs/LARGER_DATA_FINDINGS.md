# Larger-data findings, original audit and data-file notes

This page keeps the detailed research narrative that used to be the README: what the larger-data extension did and did not establish, the rules
followed, the data-file contents of the full local research release, and the known data limitations. The README now leads with the technical case
study and the development benchmark. Nothing below was changed except links and this heading. Where a sentence describes `bundle.json` rows,
`orders.json` or the per-case lookup, it describes the FULL LOCAL research release, which holds per-record material and is **not published**; the public
repository carries an aggregate-only snapshot instead (see [PUBLIC_SNAPSHOT.md](PUBLIC_SNAPSHOT.md)).

## The original summary

Research and analysis tool that examines real Indian bail judgments to surface
where similar cases (the headline comparison matches on offense category and
bail type) receive meaningfully different outcomes depending on court or region.
Custody duration is not part of that matching: it is recorded only where an order
states it (see Known data limitations).

**This is not legal advice and does not predict outcomes for real, pending
cases.** It produces pattern-consistency reports across already-decided,
publicly available judgments only.

## Status (as written when this page was the README)

Built: data ingestion and schema unification, modelling baselines, the
pre-registered consistency audit, an external check, the reliability report and
a read-only dashboard. A larger-data extension using the open AWS High Court
Judgments release is in progress and is described below, including what it
does not show.

## What is and is not established (larger data set)

This section covers only the larger-data extension. It is a descriptive,
post hoc analysis, separate from the pre-registered audit. Every number below
is an aggregate; no per-case prediction is made and no court is called
inconsistent.

**How outcomes were labelled.** An order's outcome (granted or denied) is
taken from the dataset's disposal field where it says so explicitly. Eight
courts were checked by reading the end of 120 sampled orders per court (60
recorded as granted, 60 as denied) with a language-model reader, then
re-reading a part of the sample with a second model reader. Over the eight
courts, 935 of 960 reader labels (97.4%) agree with the recorded outcome. That is agreement between model readers and the
recorded labels on a class-balanced sample (equal numbers of granted and denied), not a measured accuracy for all orders
and not a human-verified accuracy. The status of these labels is **model-validated,
not hand-checked: no human has read these orders.** A hand check of the same
sheets would take precedence if done.

**Independent agent review.** Two separate agents, on a model not used as a
reader before, reviewed 30 orders and the 48 crime-type mismatches in the
original audit data. They agreed with the earlier labels on 30 of 30 orders,
and called 16 of the 48 labels wrong (an earlier review had called 6 clear
errors). Rerunning the original audit without those 16 (post hoc) leaves no
region meeting the pre-registered standard: Punjab stays flagged but not
confirmed, and Maharashtra becomes flagged but not confirmed, which shows that
its status depends on a few labels. Status: **agent-reviewed, not hand-checked;
all readers are Claude models and no person has read these orders.** See
[docs/WRITEUP.md](WRITEUP.md).

**Described, with limits.**

- Four courts (Allahabad, Kerala, Uttarakhand, Jharkhand) have a recorded or
  rule-recovered outcome for 72 to 91% of their regular and anticipatory bail
  orders. After matching on offense type and bail type, on the 22,478 eligible orders their grant rates are
  88.3%, 83.5%, 81.8% and 77.3% (Allahabad, Uttarakhand, Jharkhand, Kerala), a
  gap of about 11.0 points (11.0 with Kerala's bail type read leniently, 8.0
  read strictly). The sampling interval for the gap is 9.3 to 12.5 points; it
  holds the labels, cell sizes and reference weights fixed, so it does not cover label, extraction or
  selection error. Letting whole decision years vary, the interval is roughly 7 to 17 points. The gap also
  depends on how it is adjusted: the pre-fixed variants give 7.2 to 24.6 points (see the write-up; a range of
  assumptions, not a confidence interval), and the Jharkhand rate depends on its "Bail" wording rule. These are
  the figures from the current generation (corrected section reader, and each order's heading checked for a bail-cancellation
  cue), which is the current measurement on every page. The corrected reader before any status was read gave 10.9 points on
  22,509 orders; the earlier reader gave 12.1 on 20,578; both are kept as the historical record. The 31 orders removed by the
  cancellation screen move the gap by 0.03 points; no order with an unreadable heading was eligible anyway, so counting them
  changes nothing (that shows only that those orders were already ineligible, not how often the rule misses a cancellation). The
  screen is a rule that no human has validated: "no cancellation cue detected" in the heading is not a verified proceeding
  type, and other proceedings (extending interim bail, suspension of sentence, surrender, appeals) are not detected, so the
  orders are not verified merits-only bail. Kerala's case types mix regular and anticipatory
  bail, so its bail type is read from the order text, and the result depends a
  little on the rule used (both are reported).
- **Jharkhand's "Bail" wording.** About half of Jharkhand's orders carry the
  disposal wording "Bail", which the dataset does not map to an outcome. A
  rule that labels this wording as granted was fixed in advance and held on a
  fresh random sample of 150 such orders (all read as granted by a model
  reader; a second model reader confirmed 20 of 20 it re-read). The other 130
  were read by one model only, and the rule rests on the wording meaning the
  same thing in every year. Status: **rule-recovered, model-validated; no human
  has read these orders.**
- This is a description of recorded and rule-recovered outcomes. It does not say why the courts
  differ, and it does not show that any court is inconsistent.

**Not established.**

- **The eight-court comparison is not valid.** In five of the eight courts,
  fewer than half of the orders carry a recorded outcome (14% to 44%). A
  random sample of the orders without a recorded outcome shows they differ
  from the recorded ones: counting them moves single courts by up to 25 points
  in both directions (two courts up by about 20 points, one down by 25), while
  the three courts with the most complete records barely move (0.1 to 1.1 points). The gap between the
  highest and lowest court is 35.4 points on recorded orders and 28.9 points
  when the sampled orders are counted: narrower, but still wide. These
  corrected rates are crude (not adjusted for offense type) and rest on model
  readers only, so the dashboard shows them on a card marked "do not compare".
- **No text-based prediction claim.** A classifier that reads the order text
  scored high, but the end of an order states its outcome, and the start of an
  order still carries decision wording. This is not evidence that the facts of
  an order determine its outcome, and it is reported as not valid evidence.
- **Other limits.** Each court has only a handful of decision years, and the
  years differ between courts; the corrected rates above do not allow for that.
  Orders without a recorded outcome were read by model readers only.
- **Rajasthan is left out on purpose.** It has the most complete records
  (96% with an outcome) and passed the same model-read label check, and its
  bail type can be read from the order text in the same way as Kerala's (the
  strict and lenient readings differ by 0.5 points). But only 56% of its
  sampled orders name an offense section, and those are 90% granted against
  75% for all sampled orders, a 14.6-point shift; in the four courts above the
  same filter moves the rate by at most 2.5 points. Its adjusted rate (about
  87%) therefore describes only orders that cite a section, not the court, and
  it is not compared with the others. The reason for the shift is not known.

**Rules followed.** Thresholds were fixed before the data were read and were
not loosened afterwards. Results that came out unfavourable (the eight-court
comparison, the text classifier) are reported as such. Outputs contain
aggregate numbers only: no names, judges, party titles, case numbers or order
text.

## Reproducing the larger-data analysis

The ordered steps, with commands, are in [docs/REPRODUCE.md](REPRODUCE.md); the reader instructions used for the
model-read label checks are in [docs/reader-instructions.md](reader-instructions.md); the framing review is in
[docs/framing-review.md](framing-review.md). Steps that need a reader (a person or a model) are marked.

## Dashboard

```bash
python scripts/build_dashboard_data.py     # builds dashboard/public/data from the saved artifacts
cd dashboard && npm install && npm run build && npm test
```

The saved artifacts under `artifacts/` are not in the repository; they are
produced by the scripts in `scripts/`. The data builder refuses to run if a
Phase 3 or external-check artifact fails the hash recorded when it was written, if a required larger-data input is missing, or if
the inputs are not one generation (it recomputes the eligible-order counts from the features table and compares them with the
saved comparison, and checks that the gap sensitivity, Cases like this and the orders file were built from the same table). The
ladder assessment names the ladder result by SHA-256 and the build refuses it for a different result. The manifest records the
hash of each input, so a build can be traced to its inputs. It does not compare an input with an earlier build's recorded value:
a larger-data file edited consistently with its siblings would be accepted, and the recorded hashes make that detectable
afterwards, not impossible. A finished build is published as an immutable release folder with one `active.json` pointer, and the
page verifies each file's SHA-256 before using it (`REPRODUCE.md`, section 8). The larger-data page is `#/larger`.

## Setup

```bash
python -m venv .venv
. .venv/Scripts/activate   # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements.txt
```

## Reproducing the unified dataset

```bash
python scripts/download_data.py
python scripts/build_unified_dataset.py
```

This downloads ILDC (Exploration-Lab/CJPE) and IndianBailJudgments-1200
(HuggingFace) into `data/raw/`, then writes the unified case table to
`data/processed/unified_cases.csv`. ILDC is a general Supreme Court corpus,
not bail-specific — it is filtered to a bail-relevant subset via keyword and
statute-section matching before unification; the exclusion count is logged,
never silently dropped.

## Larger data source

The larger-data work uses the "Indian High Court Judgments" open dataset
published on AWS Open Data (https://registry.opendata.aws/indian-high-court-judgments/); the registry entry lists CC-BY-4.0, see [ATTRIBUTION.md](ATTRIBUTION.md).
Only aggregate statistics derived from it are published; judge names, party
names and case numbers are dropped on ingest.

## What the data files of the full local release contain, and what the minimum cell size is

**This section describes the private, full local release. The public repository does not contain orders.json or the per-case lookup rows.** The local dashboard reads three files (`bundle.json`, `orders.json`, `manifest.json`). They are meant to be read together:

- `bundle.json`: aggregate tables and charts, the "Cases like this" cells (court, offence group, bail type) with at least 30
  orders, and the original audit's lookup cells with one row per case (internal id, court, year, outcome).
- `orders.json`: one row per eligible order (court, offence group, bail type, outcome, year, month, IPC section numbers and the
  open-bucket path of the public order, whose file name holds the case number). Sexual-offence rows carry no path. The orders
  page lists a group only from 5 orders; the file itself holds every row.
- The 30-order minimum on "Cases like this" is a **display rule**, not a confidentiality guarantee. It keeps a rate from resting
  on a handful of orders and keeps that page from showing a withheld group by subtraction. The orders behind each group are public
  court records and `orders.json` lists them, so a count for a group the page withholds can be worked out from that file.
  `python scripts/disclosure_report.py` prints the aggregate facts for a build (in the current build, 17 groups in the four courts
  that the page does not publish are listed in `orders.json`, all under 30 orders).

## Known data limitations

- Custody duration is available for 278 of the 1,337 cases in the original
  unified table: 271 of the 1,200 Bail1200 cases and 7 of the 137 ILDC cases
  (`custody_duration_available` is `False` for the other 1,059), so it cannot be a general matching variable. The original
  lookup page offers it as a band for the cases that have it; the headline comparison does not use it. In the larger-data
  extension it is read from the order text where stated, and it is not part of the matching either.
- Experiment verdicts are kept in three parts so a numerical pass cannot be read as approval: `numerical_gate` (did the threshold
  fixed in advance pass), `data_validity_gate` (does the evaluation support its interpretation) and `claim_allowed` (both). The
  larger-data text classifier passed its threshold numerically but its validity gate is false (the end of an order states its
  outcome, and the start still carries decision wording), so its claim is not allowed. The original result file is unchanged; a
  versioned assessment package (`assessments/ladder_v2_assessment_v1.json`, committed; it names the result file by SHA-256) records
  the gates and the reasons. `python scripts/assess_ladder_v2.py` rebuilds it from the result and checks it byte for byte.
- ILDC's bail-relevant subset is identified heuristically (regex over case
  text), not human-annotated — treat its `offense_sections` as lower
  confidence than IndianBailJudgments-1200's annotated `ipc_sections`.

## Tests

```bash
pytest -v
```
