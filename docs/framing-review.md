> **Historical record, 2026-11-04.** This page describes the private research tree as it was on that date (page counts, row counts and README line numbers refer to files that are not in this repository, or that have since moved to docs/LARGER_DATA_FINDINGS.md). It is kept as a record of the check, not as a statement about the current build.

# Framing review

Mechanical checks re-run on 2026-11-04 (TRD section 5, hard gate before calling a phase done). Question asked of every output: could a reader take it as a prediction or advice for one real case?

## Mechanical checks

| Check | Result |
| --- | --- |
| Static report, 44 pages: forbidden phrasing, active content, bad links | no problems |
| Dashboard data bundle: forbidden keys and phrasing, case fields, minimum cell size | no problems |
| Precedent orders file, 33,999 rows: numbers only, bucket keys only | no problems |
| Dashboard source, 30 files: free-text controls (textarea or text-like input) | none |
| README and docs files and dashboard source: forbidden phrases ('likely to', 'will be granted', 'will be denied', 'your case', 'your client', 'this case', 'predict', 'probability of bail', 'will get bail', 'you should') | 5 hit(s) in README and docs files, 0 in dashboard source |

The phrase checks are mechanical: they catch the listed phrases and keys, and a different wording of the same claim would pass them, so the reading below stays manual. The rendered dashboard is also checked by the guardrail tests in `dashboard/src/guardrails.test.tsx` (forbidden phrases in every rendered view, no free-text field, safe external links).

## Hits

- `README.md:7` ('predict'): **This is not legal advice and does not predict outcomes for real, pending
- `README.md:23` ('predict'): is an aggregate; no per-case prediction is made and no court is called
- `README.md:80` ('predict'): - **No text-based prediction claim.** A classifier that reads the order text
- `docs/WRITEUP.md:4` ('predict'): already made. It says nothing about any person's pending case and makes no prediction for one.*
- `docs/WRITEUP.md:18` ('predict'): - Takes already-decided public judgments only. No live cases, no free-text input, no per-case prediction anywhere.

## Reading of the hits

All hits are disclaimers: three in the README (the tool is not legal advice, no per-case prediction is made, the text classifier is not valid evidence) and two in the write-up (it makes no prediction for any case). This file is left out of the scan because it lists the forbidden phrases by design. None of them makes a claim about a case. The dashboard source has no hits.

## What was closely read by an AI agent and what was only machine-checked

The reviewer was an AI agent (a Claude Code session working on this repository). No human read these pages in a review session, and nothing here is human validation.

Closely read in full by that agent (2026-11-03): the larger-data page text as rendered (all four cards, the caveats, the selection table), the README status and larger-data sections, the write-up (`WRITEUP.md`), and the new scorecard rows. Automated checks only: the other dashboard pages, the 44 static report pages, the bundle and the orders file (phrases, keys, structure; no free-text control anywhere in the dashboard source).

Findings from the agent's reading:

- Statements are about courts or groups of decided orders ("of N comparable decided cases, M were granted bail"; "adjusted grant rate 81.4%"), never about one case or a future case. No court is called inconsistent; the larger-data page says so in its opening card and the scorecard rows say "a description, not a finding of inconsistency".
- The lookup and the orders page take only dropdown filters. Insufficient groups show "insufficient data" instead of a number.
- The precedent-order links point to the public order PDFs. The link target contains the court's own file name for the order; no case number, party name or judge name is displayed as text on any page (guarded by a test).
- Wording that could be over-read, and how it is handled: corrected crude rates for eight courts sit on a card marked "Do not compare" and say they rest on model readers only; the Jharkhand rate says it depends on a wording rule.

Open items from this review: none that block the gate. The agent did not read the other dashboard pages line by line, and no human has read them in a review session; the guardrail tests are the check for those, and any new page needs the same tests. A human read of the wording is still open.
