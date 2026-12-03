# Attribution, licences and redistribution status

**The source-code licence ([LICENSE](../LICENSE), MIT) covers only the code and original text of this repository.** It does not license any dataset, model, font or third-party package named below, and it
does not change their terms. This inventory was prepared on 3 December 2026 from the official pages linked in each row, which describe those pages as they stood on that date and not necessarily every
earlier version. A licence "read from the official page" records what the upstream declares; it is not a legal clearance of everything derived from the asset. A row marked *gated* or *unresolved* has not been
settled. The repository redistributes no dataset text, no model weights and no fitted pipelines.

## Datasets (none is redistributed in this repository)

| Asset | Used for | Licence as found | Source of that finding | Status |
|---|---|---|---|---|
| IndianBailJudgments-1200 (Sneha Deshmukh and Prathmesh Kamble; [author's dataset card](https://huggingface.co/datasets/SnehaDeshmukh/IndianBailJudgments-1200); arXiv 2507.02506) | the development benchmark; the original audit | CC BY 4.0, crediting both authors | the author's dataset card on huggingface.co, read on 3 December 2026 | **licence read from the official card.** Credit both authors and link the card. The curated dataset's licence does not by itself cover the underlying court orders (public records, drawn from public legal repositories). The repository publishes aggregates only, never the summaries. |
| Indian High Court Judgments ([AWS Open Data registry entry](https://registry.opendata.aws/indian-high-court-judgments/)) | the larger-data comparison | CC-BY-4.0; the registry names Dattam Labs as manager and supplies its own citation wording | the registry entry, read on 3 December 2026 | **licence read from the registry listing.** Use the citation wording the registry gives, and the check date above; this repository does not restate it. Only aggregates are published. |
| ILDC for CJPE (Malik et al., ACL 2021; [`Exploration-Lab/CJPE`](https://github.com/Exploration-Lab/CJPE); the download script reads the `cjpe` configuration of `Exploration-Lab/IL-TUR`) | 137 rows in the original 1,337-row table, now quarantined | **two upstream signals whose scope is not reconciled.** The CJPE README assigns CC BY-NC to the ILDC/CJPE data, and the file it names ([`CC-BY-NC`](https://raw.githubusercontent.com/Exploration-Lab/CJPE/main/CC-BY-NC)) is CC BY-NC 4.0. A separate [`LICENSE`](https://raw.githubusercontent.com/Exploration-Lab/CJPE/main/LICENSE) in the same repository is GPL-3.0. Which files each covers is not stated; the IL-TUR repository's own terms were not read. | the upstream repository, read on 3 December 2026 | **gated.** No ILDC text is in this repository; only the count (137) and aggregate historical results appear. Treat the data as non-commercial and attribution-only, and the code as separate, and do not infer that the project is compatible with either. Add nothing derived from ILDC without a decision on that scope. |
| IBPS-style third-party bail dataset (a copy of unknown provenance; outcomes extracted from judgments by the copy's own process) | the external check (aggregate rows only appear in the snapshot) | **unknown** | none for this copy. The exact copy could not be read. A research-author code repository ([`Uddeshya-Raj/IBPS-v0.2`](https://github.com/Uddeshya-Raj/IBPS-v0.2)) exists, but it does not establish this copy's lineage or the dataset's terms, and a code licence there is not a licence for the data. | **gated.** The repository does not contain the dataset; only aggregate external-check figures appear, labelled as coming from a copy of unknown provenance. Raw IBPS content is excluded. Settle the copy's origin and terms, or drop those rows, before relying on them. The owner's approval of this repository does not give rights the upstream has not granted. |

## Models (none is redistributed; no weights, no fitted pipelines)

| Asset | Used for | Licence as found | Status |
|---|---|---|---|
| [`law-ai/InLegalBERT`](https://huggingface.co/law-ai/InLegalBERT/raw/main/README.md) | historical fine-tuning and representation experiments; optional GPU scripts | MIT (the model card); its linked base, [LEGAL-BERT-SC (`nlpaueb/legal-bert-base-uncased`)](https://huggingface.co/nlpaueb/legal-bert-base-uncased), declares CC BY-SA 4.0 | the two cards, read on 3 December 2026 | **chain unresolved.** The card's MIT declaration does not settle the licence of weights derived from a CC BY-SA 4.0 base. No InLegalBERT weights and no fine-tuned weights are redistributed; all trained weights stay excluded. |
| [`convaiinnovations/laya`](https://huggingface.co/convaiinnovations/laya) | the historical decision-model experiment; optional GPU scripts | Apache-2.0; the model card says its weights and package use that licence | the official model card, read on 3 December 2026 | **licence read from the official card.** No weights are redistributed. |
| [`jaredpalmer/kev-4b`](https://huggingface.co/jaredpalmer/kev-4b), its base [`Qwen/Qwen3.5-4B-Base`](https://huggingface.co/Qwen/Qwen3.5-4B-Base), and the [`kev` code](https://github.com/jaredpalmer/kev) | the historical decision-calibration experiment (`src/bail_auditor/decision/arms.py`) | Apache-2.0 for each of the three | the three official pages, read on 3 December 2026 | **licences read from the official pages.** These cover the models and tool only; the rights in whatever data those models were trained on were not assessed. No weights, outputs or fitted pipelines are committed; only the historical figures in `docs/HISTORICAL_EVIDENCE.md`. |

## Tools used to run the experiments (not committed)

| Tool | Licence | Source |
|---|---|---|
| [`uv`](https://docs.astral.sh/uv/reference/policies/license/) | Apache-2.0 or MIT, at the user's option | the official licence policy, read on 3 December 2026 |

## Upstream code (installed from package indexes, not committed)

| Package | Licence | | Package | Licence |
|---|---|---|---|---|
| numpy, pandas, scikit-learn, scipy, joblib, jinja2, pypdf, torch (optional) | BSD-3-Clause | | datasets, huggingface_hub, pyarrow, transformers (optional) | Apache-2.0 |
| pytest | MIT | | matplotlib | Matplotlib licence (BSD-compatible) |
| defusedxml | PSF-2.0 | | | |

Python licences are stated from the well-known licences of these projects and were not re-read from each package's metadata; the benchmark environment is pinned in
[`requirements-benchmark-cpu.txt`](../requirements-benchmark-cpu.txt).

Dashboard packages (read from each installed package's `package.json` on 3 December 2026): react, react-dom, react-router-dom, vite, vitest, tailwindcss and
`@tailwindcss/vite`, jsdom, `@vitejs/plugin-react`, `@testing-library/*`, `@types/*`: MIT. d3-array, d3-scale, d3-shape, lucide-react: ISC. typescript: Apache-2.0.
axe-core (accessibility checks, development only): MPL-2.0. **gsap and `@gsap/react`: the GSAP "Standard no charge" licence ([terms](https://gsap.com/community/standard-license/)), a separate licence that is not MIT and not an OSI licence.**
Both packages are still declared in `dashboard/package.json` and its lockfile, but since the December 3, 2026 presentation redesign no page imports them (`dashboard/src/motion.ts` is no longer used) and the built page contains no GSAP code
(checked in the isolated build on 3 December 2026). The terms, as read on 3 December 2026, permit use in ordinary websites and applications and restrict building a competing visual-animation product; this repository is an ordinary portfolio
website, so replacement would not be required only because the licence is not OSI. That is an application of the stated use categories to this project, not an unconditional clearance. No GSAP source is committed here, and its own licence and
notices stay with it (they are not covered by this repository's MIT licence). Removing the two unused dependencies is a cleanup the owner may choose; it was left alone to keep the release bounded.

## Fonts

Fira Sans and Fira Code, installed through `@fontsource/*` (SIL Open Font License 1.1; copyright Google Inc. / Mozilla Foundation and the font authors). They are bundled into the built page at build time and
are not committed in the repository.

## Other assets

- No image file, logo, icon set or screenshot is committed to the repository, and the dashboard carries no decorative illustration (icons come from `lucide-react`, ISC; the browser-tab icon is a small inline SVG drawn for this project).
- `dashboard/DESIGN.md` records the presentation rules and the references consulted. It cites Unslop by Damir Sokolovsky (CC BY 4.0) and official visual guidance by URL; it copies no third-party text, logo or font.
- `dashboard/design-system/` (design notes written with a design-guidance tool) is **excluded** from the public candidate because the provenance of its guideline text is unsettled.
- The text of the project's own planning and requirements documents is the owner's. Short verbatim excerpts used by the historical page are in [HISTORICAL_EVIDENCE.md](HISTORICAL_EVIDENCE.md).

## AI assistance

An AI coding assistant (Claude, by Anthropic) was used to write and review much of the code, tests and documentation under the direction of the repository owner, who set the scope, constraints and acceptance
decisions. Independent review passes were run by other AI agents, which are not a substitute for human review. This disclosure does not divide the work between the owner and the assistant, and it should not be
read as a claim that a person verified every line.

## Still unresolved

These are upstream-rights questions. An owner's approval of this repository does not settle them, because it cannot grant rights the upstream has not granted.

1. **ILDC/CJPE:** the CC BY-NC 4.0 data file and the GPL-3.0 `LICENSE` are both present upstream, with no stated scope. No ILDC text is committed, and nothing derived from ILDC may be added until the scope is decided.
2. **InLegalBERT:** MIT on its card, CC BY-SA 4.0 on its linked base. No weights are redistributed.
3. **IBPS copy:** the exact copy's origin and terms are unknown. No raw content is committed; the aggregate external-check rows are labelled accordingly.
4. **GSAP:** declared but unused and not in the built page; the separate Standard no charge terms apply if it is installed or used again, as described above.
5. The licence declarations above were read from each upstream's page on 3 December 2026 and can change.

## Owner choices

1. Approve the MIT source licence and the copyright line in `LICENSE`, for the project's code and original text only. It preserves every third-party term above.
2. Confirm that publishing the aggregate snapshot ([PUBLIC_SNAPSHOT.md](PUBLIC_SNAPSHOT.md)) is acceptable. It holds aggregate counts and rates and no per-record material, but it includes a few cells of one or two records and offers no confidentiality guarantee.
3. Decide whether to keep the 21 Bail1200 row ids that `src/bail_auditor/audit/label_review.py` uses for the historical exclusion reruns. They are not needed to display the dashboard. If they are removed later, the rerun needs an explicit private-input path, not a silent change.
