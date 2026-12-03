import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, TriangleAlert } from "lucide-react";
import { useData } from "../data";
import { Card, Chip, PageHeader } from "../components/ui";
import { int, num } from "../lib/format";

const ACTION = "inline-flex min-h-11 items-center gap-2 rounded-lg px-4 text-sm font-semibold no-underline transition-colors duration-200";

function Section({ id, n, title, children }: { id: string; n: number; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} data-reveal className="case-study-section mb-10 border-t border-border pt-7">
      <h2 id={id} className="flex items-baseline gap-3 text-xl"><span className="num text-sm text-muted-ink">{n}.</span>{title}</h2>
      <div className="mt-5 space-y-5">{children}</div>
    </section>
  );
}

function Population({ tone, label, title, children, to, cta }: { tone: "pending" | "info" | "passed"; label: string; title: string; children: ReactNode; to: string; cta: string }) {
  return (
    <article data-reveal className="population-panel flex min-w-0 flex-col border-t-2 border-primary pt-4">
      <div className="mb-3"><Chip tone={tone} wrap>{label}</Chip></div>
      <h3 className="text-lg font-semibold">{title}</h3>
      <div className="mt-3 flex-1 space-y-3 text-sm leading-relaxed">{children}</div>
      <Link to={to} className="mt-4 inline-flex min-h-11 items-center gap-2 text-sm font-medium">{cta}<ArrowRight size={14} aria-hidden /></Link>
    </article>
  );
}

export function CaseStudyView() {
  const { bundle, manifest } = useData();
  const { overview, larger } = bundle;
  const exp = bundle.experiments ?? null;
  const gap = larger ? larger.spread.point * 100 : null;
  const range = larger?.gap_variants?.range ?? null;
  const cohort = exp?.benchmark.cohort ?? null;
  const sel = exp?.benchmark.selection ?? null;
  const champion = exp?.benchmark.models.find((m) => m.id === sel?.champion) ?? null;
  const runner = exp?.benchmark.models.find((m) => m.id === sel?.runner_up) ?? null;
  const constant = exp?.benchmark.models.find((m) => m.family === "constant_train_majority") ?? null;
  const ladder = larger?.ladder ?? null;
  const tail = ladder?.models.find((m) => m.key === "T_tail_control");
  return (
    <>
        <PageHeader
          title="From noisy court records to a reproducible legal-NLP evaluation"
          lead="A technical case study: how an offline research pipeline was built, what it measured, which claims failed, and what none of it shows."
        >
          <div className="mt-4 flex flex-wrap gap-3">
            <Link to="/larger" className={`${ACTION} bg-primary text-white hover:text-white`}>Explore findings <ArrowRight size={16} aria-hidden /></Link>
            <Link to="/experiments" className={`${ACTION} border border-primary text-primary hover:bg-muted`}>Inspect ML experiments <ArrowRight size={16} aria-hidden /></Link>
          </div>
        </PageHeader>

      <Card data-reveal className="mb-8 flex gap-3 border-accent bg-accent-soft/40" aria-label="What this project is and is not">
        <TriangleAlert className="mt-0.5 shrink-0 text-accent" size={20} aria-hidden />
        <div className="space-y-2 text-sm leading-relaxed">
          <p><strong>Read this first.</strong> This is an offline research project on decided bail orders. It describes patterns across orders that are already decided. It is not legal
            advice, it estimates nothing about any pending matter, and it has no tool that scores a described situation.</p>
          <p>Its outcome labels come from a dataset's own annotation or from model readers on samples; no person has verified them as legal truth.</p>
        </div>
      </Card>

      {(larger || (champion && cohort)) && (
        <section aria-label="Results at a glance" className="case-study-results mb-8">
          <dl className="grid grid-cols-1 gap-6 md:grid-cols-2">
            {larger && gap !== null && (
              <div>
                <dt className="text-sm font-medium text-muted-ink">Four-court descriptive comparison, adjusted for offence and bail type</dt>
                <dd className="mt-2">
                  <p className="result-value num text-3xl font-semibold text-heading">{gap.toFixed(1)} <span className="result-unit text-sm font-normal">percentage points</span></p>
                  <p className="mt-2 text-sm">Gap between the highest and lowest of four courts across {int(larger.n_eligible)} decided orders; its interval and a wider sensitivity range are on the Larger data set page. No causal claim and no claim of equal case facts.</p>
                </dd>
              </div>
            )}
            {champion && cohort && (
              <div>
                <dt className="text-sm font-medium text-muted-ink">Development ML benchmark, provisional champion</dt>
                <dd className="mt-2">
                  <p className="result-value num text-3xl font-semibold text-heading">{champion.mean_macro_f1.toFixed(3)} <span className="result-unit text-sm font-normal">mean fold macro-F1</span></p>
                  <p className="mt-2 text-sm">{int(cohort.rows_admitted)} previously exposed summaries. Source-label agreement only, not a check of legal correctness; chosen and scored on the same folds, so optimistic; probabilities uncalibrated; no human validation.</p>
                </dd>
              </div>
            )}
          </dl>
        </section>
      )}

      <Section id="problem" n={1} title="Problem and scope">
        <p className="max-w-3xl text-sm">The question: do similar bail orders end differently in different High Courts, and how far can any text model be trusted to say anything about outcomes? The unit of analysis is one decided
          order. The project measures; it does not advise. Three kinds of work sit under that question, and they use different populations, so the page keeps them apart.</p>
        <div className="grid grid-cols-1 gap-7 xl:grid-cols-3">
          <Population tone="pending" label="Original audit, historical" title="The first project table and audit" to="/" cta="Open the original audit">
            <p><span className="num font-semibold">{overview.total}</span> rows in the project table; <span className="num font-semibold">{overview.eligible}</span> eligible after its own exclusions.</p>
            <p>{overview.headline}</p>
            <p className="text-muted-ink">Kept as a record. It also carries the failed label check on external data and a decision model that did not beat its baseline.</p>
          </Population>
          <Population tone="info" label="Current comparison, descriptive" title="Four-court comparison" to="/larger" cta="See the larger data set">
            {larger && gap !== null && range ? (
              <>
                <p><span className="num font-semibold">{int(larger.n_eligible)}</span> orders from {larger.courts.length} courts. After matching on offence type and bail type, the highest and lowest courts differ by
                  about <span className="num font-semibold">{gap.toFixed(1)}</span> percentage points.</p>
                <p>Conditional sampling interval <span className="num">{(larger.spread.ci_low * 100).toFixed(1)} to {(larger.spread.ci_high * 100).toFixed(1)}</span>. A separate range across alternative adjustments:
                  <span className="num"> {range.low.toFixed(1)} to {range.high.toFixed(1)}</span>. These are different quantities.</p>
                <p className="text-muted-ink">An adjusted descriptive comparison. It supports no causal reading and no claim that cases had equal facts. The eight-court card is diagnostic and not comparable.</p>
              </>
            ) : <p>This build has no larger data set.</p>}
          </Population>
          <Population tone="passed" label="New benchmark, development" title="Development ML benchmark" to="/experiments" cta="Inspect the experiments">
            {cohort ? (
              <>
                <p><span className="num font-semibold">{int(cohort.rows_admitted)}</span> source-annotated Bail1200 summaries in <span className="num">{int(cohort.groups)}</span> groups; {int(cohort.excluded[0]?.n ?? 0)} ILDC rows excluded as unusable targets.</p>
                <p>Previously exposed summaries, grouped cross-validation, agreement with the source label, uncalibrated probabilities.</p>
                <p className="text-muted-ink">No trained classifier, including the transformer, produces the court comparison: its rates are counted from orders.</p>
              </>
            ) : <p>This build has no experiments summary.</p>}
          </Population>
        </div>
      </Section>

      <Section id="pipeline" n={2} title="Data and pipeline">
        <ol role="list" className="pipeline-list grid list-none grid-cols-1 gap-x-8 p-0 md:grid-cols-2" aria-label="Pipeline, in order">
          {[
            ["Collect", "Open court records and a published bail dataset, with source hashes kept."],
            ["Read and label", "Versioned readers pull sections, bail type and cancellation status; outcomes come from the source or a recorded rule."],
            ["Decide what may supervise", "Each row carries a target status. Inferred labels are quarantined and never reach a model."],
            ["Group and split", "Identical inputs stay together. Folds are stratified and grouped, and the separation is asserted."],
            ["Fit and score", "Every learned part is fitted on the training fold only. Models are compared with proper scores."],
            ["Save and replay", "Fitted pipelines are saved with hashes, reloaded and replayed from files."],
            ["Release", "Results are built into immutable, hash-checked releases. The page refuses a file that does not match."],
            ["Present", "A read-only research dashboard. It accepts no free text."],
          ].map(([t, d], i) => (
            <li key={t} className="flex min-w-0 gap-4 border-b border-border py-4">
              <span className="num shrink-0 pt-0.5 text-xs text-muted-ink">Step {i + 1}</span>
              <div>
                <p className="text-sm font-semibold">{t}</p>
                <p className="mt-1 text-sm leading-relaxed text-muted-ink">{d}</p>
              </div>
            </li>
          ))}
        </ol>
        <details className="rounded-xl border border-border bg-card p-5 shadow-card">
          <summary className="cursor-pointer text-base font-semibold">Technical detail: provenance, quarantine, grouping, train-only fitting, replay</summary>
          <ul className="mt-3 list-disc space-y-2 pl-5 text-sm">
            <li><strong>Target status.</strong> A row is a source annotation, a human-backed adjudication with provenance, or quarantined. The ILDC label is the appeal's result as that dataset defines it; a bail keyword does not show it means bail granted, so {exp ? int(exp.benchmark.cohort.excluded[0]?.n ?? 0) : "those"} such rows are excluded. A model's review is never a target.</li>
            <li><strong>Grouping.</strong> Records with identical normalized input share a stable group id and stay in one fold. Groups with conflicting labels would be reported and left unaltered; related-matter identity is not available, so near-duplicate and shared-title counts are reported as descriptive checks only.</li>
            <li><strong>Train-only fitting.</strong> Vocabularies, inverse document frequencies and class priors are fitted inside each training fold. After each fit the fitted vectorizer must equal a refit on the training texts alone.</li>
            <li><strong>Training-derived baseline.</strong> The constant model takes its class from training labels and is scored on held-out labels, so it can score below one half on a fold with a different mix.</li>
            <li><strong>Persistence and replay.</strong> Evaluated fold pipelines reproduce their held-out output after reload; the refitted champion reproduces its own recorded batch. The second check is in-sample and proves the file works, not that the model generalizes. Files are opened only after a checksum and manifest check.</li>
            <li><strong>Identities.</strong> Application <span className="num">{__APP_REVISION__}</span>; analysis release <span className="num">{bundle.meta.release.id}</span>; experiments summary <span className="num">{exp?.identity.experiments_id ?? "none in this build"}</span>; data build <span className="num">{manifest.build_id}</span>. The analysis release is untouched by adding the benchmark evidence, and the data identities do not change with the application.</li>
          </ul>
        </details>
      </Section>

      <Section id="experiments" n={3} title="Experiments">
        <p className="max-w-3xl text-sm">Five groups, shown separately because each answers a different question on a different population: the new development benchmark, then four earlier experiments (language model against lexical
          baseline, representation retrieval, decision calibration, and the head, tail and structured text controls). Where an original artifact is missing the figures are marked as a written summary only, and nothing was reconstructed.</p>
        <div className="flex flex-wrap gap-3">
          <Link to="/experiments" className="inline-flex min-h-11 items-center gap-1 text-sm font-medium">Development benchmark <ArrowRight size={14} aria-hidden /></Link>
          <Link to="/experiments?view=historical" className="inline-flex min-h-11 items-center gap-1 text-sm font-medium">Historical experiments <ArrowRight size={14} aria-hidden /></Link>
          <Link to="/experiments?view=lab" className="inline-flex min-h-11 items-center gap-1 text-sm font-medium">Leakage and robustness lab <ArrowRight size={14} aria-hidden /></Link>
        </div>
      </Section>

      <Section id="findings" n={4} title="Findings and decisions">
        <ul className="max-w-4xl list-disc space-y-3 pl-5 text-sm">
          <li><strong>A simple lexical model was kept.</strong> {champion && runner && sel ? (
            <>In the new benchmark the provisional champion ({champion.label}) scores {num(champion.mean_macro_f1, 3)} mean fold macro-F1 against {num(runner.mean_macro_f1, 3)} for {runner.label}: a lead of {num(sel.margin_over_runner_up, 4)}
              {Math.abs(sel.margin_over_runner_up) < sel.champion_fold_sd ? <>, smaller than the champion's own spread across folds ({num(sel.champion_fold_sd, 3)})</> : <> beside a spread across folds of {num(sel.champion_fold_sd, 3)}, measured on the same folds that chose it</>}, so no superiority is established.
              {constant ? <> The training-majority constant scores {num(constant.mean_macro_f1, 3)}.</> : null}</>
          ) : "The experiments summary is not part of this build."} Earlier, a fine-tuned language model did not beat a lexical baseline on a different population; that result survives only as a written summary.</li>
          <li><strong>A contaminated result was blocked, not celebrated.</strong> {ladder && tail ? (
            <>A model reading only the end of an order scores {num(tail.macro_f1, 3)} macro-F1 because the closing text states the outcome, and the start of the order still carried decision wording. The numerical bar was met, the validity gate was not, and the claim is not allowed.</>
          ) : "The text-ladder controls are not part of this build."}</li>
          <li><strong>A wider comparison was limited.</strong> {larger?.wider ? <>The all-court card ({int(larger.wider.n_eligible)} orders, {larger.wider.courts.length} courts) is shown as not comparable, because in several courts most orders carry no recorded outcome.</> : "The eight-court card is not part of this build."}</li>
          <li><strong>The court difference is descriptive.</strong> {gap !== null ? <>About {gap.toFixed(1)} percentage points between the highest and lowest of four courts, after matching. It is not evidence of bias, and it does not say the cases had equal facts.</> : "The larger data set is not part of this build."}</li>
        </ul>
      </Section>

      <Section id="reproduction" n={5} title="Reproduction and contributions">
        <Card data-reveal>
          <h3 className="text-base font-semibold">Reproduce the benchmark</h3>
          <p className="mt-2 text-sm text-muted-ink">These commands are the full research path. The run needs the private target-status table; its bundle, fitted models and per-record results stay private, so a public clone does not reproduce the real-data scores.
            The protocol was committed before the code and before any result in the research history; a public repository that starts from one snapshot commit cannot show that order, so the protocol&apos;s SHA-256 recorded in the run is what ties the retained run to it.</p>
          <p className="mt-2 text-sm">A public clone can instead install the committed snapshot (<span className="num break-all">python scripts/install_public_snapshot.py</span>) and run the invented-data workflow (<span className="num break-all">python scripts/run_synthetic_demo.py</span>, whose scores mean nothing about real orders).</p>
          <details className="mt-3">
            <summary className="cursor-pointer text-sm font-semibold">Research-path commands</summary>
            <div role="region" aria-label="Commands, scrolling area" tabIndex={0} className="mt-2 overflow-x-auto rounded-lg bg-muted">
              <pre className="p-3 text-xs">{`python -m pip install -r requirements-benchmark-cpu.txt
python scripts/run_dev_benchmark.py run
python scripts/run_dev_benchmark.py verify --run-dir artifacts/experiments/dev_cv_bail1200_v1/<run_id>
python scripts/export_experiments.py
python scripts/build_dashboard_data.py --experiments artifacts/experiments/experiments_public_v1.json`}</pre>
            </div>
          </details>
        </Card>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Card data-reveal>
            <h3 className="text-base font-semibold">Implemented, measured, found, and still open</h3>
            <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm">
              <li><strong>Implemented:</strong> readers, target status and quarantine, grouped evaluation, saved and replayable pipelines, immutable releases, this dashboard.</li>
              <li><strong>Measured:</strong> a descriptive court comparison with its sensitivity range, and a development benchmark of three fixed models.</li>
              <li><strong>Found:</strong> outcome wording survives masking; a strong score can fail its validity gate; a larger model did not beat its baseline.</li>
              <li><strong>Open:</strong> human validation of the labels, adjudication of the quarantined rows, a screen-reader pass and operating-system forced-colours testing.</li>
            </ul>
          </Card>
          <Card data-reveal>
            <h3 className="text-base font-semibold">How it was made</h3>
            <p className="mt-2 text-sm">The project was developed with substantial help from an AI coding assistant, which wrote and revised much of the code, tests and documentation under the owner's direction.
              This page does not divide the work between them; the repository history and the written reviews are the record. Separate AI agents also reviewed the work. None of that is human validation of the data.</p>
          </Card>
        </div>
        <details className="rounded-xl border border-border bg-card p-5 shadow-card">
          <summary className="cursor-pointer text-base font-semibold">A 90-second walkthrough</summary>
          <ol className="mt-3 list-decimal space-y-1.5 pl-5 text-sm">
            <li><strong>15 s, question and scope.</strong> Read the notice at the top of this page: decided orders, descriptive, no advice.</li>
            <li><strong>15 s, data and versioning.</strong> Section 2: the pipeline, the quarantine of inferred labels, and the three separate populations.</li>
            <li><strong>20 s, model comparison.</strong> <Link to="/experiments" className="underline">ML experiments</Link>: three fixed models, fold dots, fold means against combined scores, a provisional champion.</li>
            <li><strong>20 s, current finding.</strong> <Link to="/larger" className="underline">Larger data set</Link>: the four-court difference with its interval and its separate sensitivity range.</li>
            <li><strong>15 s, a validity control.</strong> <Link to="/experiments?view=lab" className="underline">The lab</Link>: the end-of-order control and why a strong score failed its gate.</li>
            <li><strong>5 s, limits.</strong> Previously exposed data, source labels, no human validation.</li>
          </ol>
        </details>
      </Section>
    </>
  );
}
