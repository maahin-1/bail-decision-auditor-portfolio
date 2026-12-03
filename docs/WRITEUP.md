# Bail Decision Pattern & Consistency Auditor: what was built, what it shows, what it does not

*Written 2026-11-03; later sections were added up to 2026-11-12 and are older than the rest of this repository's documents. This is a research tool, not legal advice. It describes patterns across bail decisions that courts have
already made. It says nothing about any person's pending case and makes no prediction for one.*

## In one paragraph

The question was whether similar bail cases get different outcomes depending on the court. I built a pipeline that takes real,
public Indian bail judgments, groups them by offense and bail type, and compares grant rates between courts, together with a
read-only dashboard and a reliability report. The honest result is mixed. On the original, small datasets (about 1,300 cases) the audit
confirmed **no** regional inconsistency, and it was too small to find one unless the gap was very large. On a much larger open
dataset (tens of thousands of High Court orders), four courts can be compared on a like-for-like basis only in a limited sense:
their grant rates differ by about 11 points (11.0, current generation) after matching on offense category and bail type. The
matching does not cover decision year, custody time or the details of the offense, and other reasonable choices move the gap
anywhere from about 7 to 25 points (a range of assumptions, not a confidence interval). That is a description of recorded outcomes. It does not show that any court is
inconsistent, and it does not say why the courts differ. Several things I tried did not work, and I report them as failures.

## What the tool does

- Takes already-decided public judgments only. No live cases, no free-text input, no per-case prediction anywhere.
- Groups cases by offense category and bail type (regular or anticipatory), then compares outcomes between courts.
- Every number is a count or rate over decided orders. In the full local build a "precedent lookup" takes only dropdown filters and returns
  "of N comparable decided cases, M were granted bail", or "insufficient data" for small groups. The public snapshot leaves that page out.
- A scorecard lists every check, whether it passed, and the bar that was set in advance.

## What I found

| Question | Result |
| --- | --- |
| Original audit (1,063 of 1,337 cases, all from the IndianBailJudgments-1200 dataset): does any region differ enough to call a finding? | No. No region met the pre-registered standard; one signal (Punjab) was flagged but not confirmed. A later post-hoc rerun without suspect labels also flags Maharashtra, again not confirmed (see "Independent agent review"). The audit could confirm a 20-point regional gap only about 41% of the time, so finding nothing does not show the courts are consistent. |
| Larger data, four courts (Allahabad, Kerala, Uttarakhand, Jharkhand): grant rates after matching on offense and bail type (current generation, 22,478 eligible orders) | 88.3% (Allahabad), 83.5% (Uttarakhand), 81.8% (Jharkhand) and 77.3% (Kerala). The gap is 11.0 points (sampling interval 9.3 to 12.5, which holds labels, cell sizes and reference weights fixed and does not cover label, extraction or selection error), or 7.4 to 16.7 if whole decision years are allowed to vary; 8.0 points with Kerala's bail type read strictly. The corrected reader before cancellation status gave 10.9 points on 22,509 orders, and the earlier reader 12.1 points on 20,578; both are kept as the historical record (see the section-reader and cancellation rows). |
| How much does the 11-point gap depend on how it is adjusted? (post hoc; the 2026-11-06 variants, unchanged, rerun once on the current generation on 2026-11-12) | A lot. Across the variants the gap runs from 7.2 to 16.9 points with the four courts' own mixes as the reference, 13.9 with offense type only, 11.7 with decision year added, 9.2 for decisions up to 2023, and 11.6 unadjusted. Allahabad is highest in every variant and Kerala is lowest under these ordinary mixes. Jharkhand is the weak point and changes that: counted on recorded outcomes only (63.2%) the gap is 24.6 points and Jharkhand is the lowest court, and if only 90% of its "Bail" orders were granted its rate falls to 76.7%, below Kerala's 77.3%. The range is a range of assumptions, not a confidence interval. (The earlier section reader's run gave 8.6 to 25.4 points, and the corrected reader before cancellation status 7.2 to 24.5.) |
| Extraction status and cancellation status (post hoc, 2026-11-12; rules fixed in a dated amendment before the pass was run) | Every cached order PDF (73,966) was reread once: 52,404 parsed, 21,545 readable with no offence section (a result, not a failure), 14 with no extractable text, 3 unreadable; 0 worker failures, and the recomputed sections equalled the stored ones in every row. Each order's heading was checked for a bail-cancellation cue: 106 have one, 27 could not be read, 73,833 show none. That last state means only "no cancellation cue detected": a rule result no human has validated, not a verified merits proceeding, and its sensitivity is unmeasured; proceedings other than cancellation are not detected. In the four courts the primary population drops from 22,509 to 22,478 orders (31 cancellation cues; no eligible order had an unreadable heading, so counting those changes nothing) and the gap moves from 10.93 to 10.96 points. The eight-court table drops from 40,084 to 40,032 and the strict Kerala reading from 20,466 to 20,435. The order pointers file drops from 36,815 to 36,764. Earlier tables and results are kept unchanged. A review of the rule on a sample read by people is prepared, not done. |
| ILDC rows as supervision for a bail model (2026-11-12) | The 137 ILDC rows in the original table were given a bail target by the loader from ILDC's own label (1 = appeal accepted). That is an inference, not a bail outcome. Each row now keeps ILDC's label and the inference separately and is quarantined: a new validated experiment takes only Bail1200's own annotation (1,200 rows) and ILDC rows with a human-backed adjudication under the provenance contract (a model's review never counts, and the contract's attestation is a statement, not proof that a person read the order). None is adjudicated. The audit's population was already Bail1200 only (1,063 eligible), so no audit figure changes. |
| Section reader fix (post hoc, 2026-11-06) | The reader missed the main offense in "Section 302 r/w 34" style lists. Rereading the four courts raised Kerala's share of orders with an offense category from 53% to 79% and moved the gap from 12.1 to 10.9 points (10.0 to 8.0 with the strict Kerala reading). The order of the courts is unchanged. The change is under the 2-point line fixed beforehand. That line judged whether the headline was stable; it did not justify showing two measurement versions side by side. By a dated amendment of 2026-11-11 the corrected reader is the current one on every page (the four-court comparison, its strict reading, the eight-court card, the gap variants, Cases like this and the order pointers), and the earlier figures are kept as the record. |
| Does the choice of how Kerala's bail type is read matter? | A little (gap 11.0 against 8.0 points on the current generation; 12.1 against 10.0 on the earlier section reader). Both readings are reported. |
| Eight courts instead of four | Not comparable. In five of the eight, fewer than half of the orders carry a recorded outcome, and the orders without one differ from the rest (counting a random sample of them moves single courts by up to 25 points in both directions). The dashboard shows this on a card marked "do not compare". |
| Eight courts, current generation (2026-11-12) | Still not comparable. The gap is 29.9 points (27.9 to 31.9) on 40,032 eligible orders (40,084 before the cancellation screen), with the lowest-labelled court at 14% of orders carrying a recorded outcome. Correcting the section reader does not change that. A diagnostic only. |
| A fifth court (Rajasthan) | Left out on purpose. Only 56% of its sampled orders name an offense section, and those are 90% granted against 75% for all sampled orders. The filter changes the picture there by 14.6 points, but by at most 2.5 points in the four published courts. |

## What did not work (reported as failures, not tuned away)

- **Fine-tuning a legal language model for bail outcomes.** It scored macro-F1 0.674 against 0.715 for a plain bag-of-words
  baseline, so the bar (at least 0.70 and within 0.02 of the baseline) was missed.
- **Grouping cases by text similarity.** Neither embedding type recovered offense-section structure well enough (lift 1.917
  and 1.897 against a bar of 2.0), so the audit uses simple, rule-based groups.
- **A third-party copy of a second dataset (IBPS).** 53 of 60 outcome labels clearly correct against a bar of 54, so it was
  not used.
- **An open "decision" model trained for calibrated confidence.** Its Brier score was 0.037 worse than the baseline.
- **A text classifier on the larger data.** It scored high, but the end of an order states its outcome, so the score does not
  show that the facts of a case determine the result. Reported as "not valid evidence".

## How far the labels can be trusted

The larger dataset has no clean "granted" or "denied" column for many orders. Labels come from the court's own disposal field
where it says so explicitly. They were checked by model readers on samples, not by a person (next paragraph).

- **No person has read these orders.** The checks were done by two model readers (Claude Sonnet first, Claude Opus second, both
  blind to the recorded outcome). Across eight courts, 935 of 960 reader labels (97.4%) agreed with the recorded outcome. That is agreement
  with the recorded labels on a class-balanced sample (equal numbers of granted and denied orders per court), not a measured
  accuracy for all orders and not a human-verified accuracy. Both readers are the same family of model, so they could share
  blind spots. The status is "model-validated", never "hand-checked".
- **Jharkhand.** About half of its orders carry the wording "Bail", which the dataset does not map to an outcome. I fixed a rule
  in advance (the wording means granted) and tested it on 150 fresh random orders: all 150 were read as granted, and the
  second reader confirmed the 20 it re-read. The other 130 were read by one model only, and the rule assumes the wording meant
  the same in 2020 and 2021 as later (in those years most orders carry it and the few recorded ones are mostly refusals).
- **Offense type** is read from the sections the order cites. Orders that cite none are not in the comparison. In the four
  published courts this changes the crude grant rate by at most 2.5 points; the effect on the matched gap was not measured.
  The section reader was found to miss the main offense when an auxiliary section follows "read with" or "r/w" (for example
  "Section 302 r/w 34"), so some orders were dropped that should be kept. This was fixed and the four courts reread: the matched gap moved by
  about 1 point (see the table above). The eight-court tables and the order pointers were reread on 2026-11-11 under the same reader (two of 73,966 PDFs could not be reread in that run, and a third, in the four-court tables, in the 2026-11-06 run: three distinct unreadable files, two Jharkhand and one Kerala, which keep the earlier reader's sections as a fallback measurement; none of them was an eligible order); the eight-court comparison stays not comparable. In the four courts the added orders are exactly orders that had no offence category before the reread (1,931 lenient, 1,257 strict, none removed).
- **Years.** Each court has about six decision years, unevenly covered. The year-resampled interval allows for this, but only
  roughly.

## How it was kept honest

- Bars and rules were fixed and dated before the data were read, in a private log of amendments. Thresholds were never loosened
  after a result. A court or method that failed a bar was excluded. Two cases need a fuller account. The first model reading
  of Kerala and Uttarakhand used the last 1,000 characters of each order and left many items unclear (18 and 10 of 120). It
  was repeated on the last 3,000 characters under a dated amendment that changed the instrument and kept the bars. Also, the
  human hand check originally planned was replaced by model readers, and the originally fixed audit method for the larger
  data was replaced by the standardised comparison. Both are recorded in the private log of amendments, and
  both are changes to the original plan.
- Every new analysis after the original audit is labelled "post hoc and descriptive".
- A framing review re-runs the mechanical checks (forbidden phrasing, no free-text input, structure of every output) and
  records a reading of the outputs: [framing-review.md](framing-review.md).
- The pipeline can be rerun from public data: [REPRODUCE.md](REPRODUCE.md). The instructions given to the model readers are in
  [reader-instructions.md](reader-instructions.md). The code and tests are in the repository (hundreds of tests; run `python -m pytest -q` for the current count).
- The work was done with an AI coding assistant (Claude), including the model readers described above. That is part of why a
  human check matters.

## Independent agent review

I delegated two review sheets to separate AI agents, blind to the earlier labels, on a model not used as a reader before. The
rules for reading the result were fixed first. This is an agent review, not a human check.

- **30 orders:** the agent agreed with the earlier labels on 30 of 30, including 10 of 10 early Jharkhand "Bail" orders. A sample
  this small can catch a systematic error but cannot establish a precise accuracy.
- **48 crime-type mismatches in the original dataset:** 13 fitting, 16 wrong and 19 arguable. An earlier review had called 6 clear
  errors and 12 arguable. The agent called all 6 wrong, and 10 of the 12 arguable ones wrong as well. So more labels may be wrong than
  first recorded, which is about 1.5% of the 1,063 audited cases rather than about 0.6%.
- **The audit without those 16 cases (post hoc, one run, rules fixed first):** still no region meets the pre-registered standard.
  Punjab stays flagged but not confirmed (q 0.025 in the main run, 0.008 here). Maharashtra moves from not flagged to flagged but
  not confirmed (q 0.062 in the main run, 0.048 here, against a line of 0.05). It had already crossed that line in the earlier
  check that removed only the 6 clear errors (q 0.040), so its status depends on a few labels. Six of the 16 removed cases are from
  Maharashtra, and the 16 are not a random sample of label errors, so the removal is not neutral between regions. The pre-registered
  result stays as it was.

## What a person still needs to do

1. Read a small sample of the orders (about 20 to 30, including some Jharkhand orders from 2020 and 2021) and compare them with
   the model readers' labels. A person's labels would take precedence over the model's. This is still not done.
2. Review the cross-check mismatches listed in the project's requirements document (kept private). The owner's own review is still not done.
3. Treat the four-court gap as a pointer for further questions (case mix, years, how courts record outcomes), not as a finding
   about any court.

## Where to look

- Dashboard (read-only, local): `python scripts/serve_dashboard.py`, then open the larger-data page.
- Reliability report: generated locally into `reports/` by `python scripts/build_report.py` (needs the private inputs; not part of this repository).
- Scorecard: the Reliability page of the dashboard, or the report's first page.
