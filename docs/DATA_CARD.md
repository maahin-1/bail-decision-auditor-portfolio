# Data card

Three populations are used in this project. They are different data, with different uses, and are never merged into one table of results.

## 1. The development benchmark: IndianBailJudgments-1200 ("Bail1200")

- **What.** 1,200 bail-order fact summaries, each with the dataset's own recorded outcome (granted or denied) and structured fields. The benchmark admits all 1,200:
  736 granted, 464 denied. Median summary length 369 characters.
- **Source.** Sneha Deshmukh and Prathmesh Kamble, IndianBailJudgments-1200 ([author's dataset card](https://huggingface.co/datasets/SnehaDeshmukh/IndianBailJudgments-1200);
  arXiv 2507.02506). The author's card states CC BY 4.0 (read on the official page, 3 December 2026). See [ATTRIBUTION.md](ATTRIBUTION.md).
- **Not in this repository.** The summaries are not redistributed here. Download them with `python scripts/download_data.py`.
- **Label meaning.** The outcome is the dataset's annotation. It has not been verified against the orders by a person, and no claim of legal accuracy is made.
- **Preparation.** Known outcome phrases are masked in each summary (391 summaries changed). Masking does **not** make the input facts-only: 216 masked summaries still contain a decision word.
  Records with identical normalized masked text form one group (1,198 groups; 2 groups repeat an input; no group has conflicting labels).
- **Use.** Grouped five-fold cross-validation of three fixed CPU models ([MODEL_CARD.md](MODEL_CARD.md), [DEV_BENCHMARK.md](DEV_BENCHMARK.md)). The records were used in earlier work, so every score is a development estimate.
- **Known gaps.** One dataset, short summaries; no court, time or related-matter holdout; no docket numbers, so related matters cannot be identified reliably.

## 2. The larger-data comparison: Indian High Court Judgments

- **What.** Decided High Court orders (22,478 eligible orders across four courts in the current comparison; a wider eight-court view is shown as diagnostic and not comparable).
  Only aggregate statistics are published; judge names, party names and case numbers are dropped on ingest.
- **Source.** The open "Indian High Court Judgments" dataset on AWS Open Data (registry entry lists CC-BY-4.0). See [ATTRIBUTION.md](ATTRIBUTION.md).
- **Labels.** The outcome comes from the dataset's disposal field where it is explicit, or from a rule fixed in advance (Jharkhand's "Bail" wording). Model readers checked a class-balanced
  sample per court; **no person has read these orders**. These are model-validated, not hand-checked.
- **Not in this repository.** The orders, their metadata and the parquet feature tables.
- **What the numbers are.** A descriptive comparison after matching on offence type and bail type: about 11.0 percentage points between the highest and lowest of four courts, conditional
  sampling interval 9.3 to 12.5, and a separate range of 7.2 to 24.6 across pre-fixed alternative adjustments (a range of assumptions, not a confidence interval). It does not say why courts differ,
  it is not evidence of bias, and it does not say the cases had equal facts.

## 3. The original audit table (historical)

- **What.** A unified table of 1,337 rows: Bail1200 (1,200) plus 137 ILDC rows. Used by the first pre-registered consistency audit and by the early model experiments.
- **ILDC.** The Indian Legal Documents Corpus (Supreme Court, Malik et al., ACL 2021). Its label is the appeal's result as that corpus defines it; a bail keyword does not show it means bail granted, so
  the 137 rows' inferred bail target is **quarantined**: they are excluded from every current model and comparison. Their licence terms are not settled here (see [ATTRIBUTION.md](ATTRIBUTION.md)).
- **Kept as a record.** The original audit's results and the failed external label check remain on the dashboard's overview pages, marked historical.

## What none of this is

Not legal advice, not a prediction of any pending matter, not a validated measure of how courts decide, and not human-reviewed labels. Human validation of labels and adjudication of the ILDC rows remain open.
