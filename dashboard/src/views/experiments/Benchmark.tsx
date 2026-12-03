import { useState } from "react";
import { Card, ChartFrame, Chip, DataTable, Scroll } from "../../components/ui";
import { FoldDots } from "../../components/charts/FoldDots";
import { ReliabilityDiagram } from "../../components/charts/Reliability";
import type { DecisionArm, Experiments, ExperimentModel } from "../../types";
import { int, num, pct, signed } from "../../lib/format";

type Benchmark = Experiments["benchmark"];

/** Reliability bins of one benchmark model, in the shape the existing diagram draws. Empty bins are left out. */
const asArm = (m: ExperimentModel): DecisionArm => ({
  arm: m.id, form: "raw", brier: m.pooled.brier, log_loss: m.pooled.log_loss, ece: 0, macro_f1: m.pooled.macro_f1, accuracy: m.pooled.accuracy,
  reliability: m.reliability.filter((b) => b.n > 0).map((b) => ({ bin: b.bin, n: b.n, mean_confidence: b.mean_stated ?? 0, observed_rate: b.observed_granted ?? 0 })),
  vs_baseline: null, verdict: null,
});

function Confusion({ m }: { m: ExperimentModel }) {
  const [[dd, dg], [gd, gg]] = m.pooled.confusion;
  return (
    <Scroll label={`Confusion matrix, ${m.label}`} className="min-w-0">
      <table className="data" aria-label={`Combined out-of-fold confusion matrix, ${m.label}`}>
        <caption>{m.label}</caption>
        <thead>
          <tr><th scope="col">Source label</th><th scope="col" className="n">Model says denied</th><th scope="col" className="n">Model says granted</th></tr>
        </thead>
        <tbody>
          <tr><th scope="row">Denied</th><td className="n num">{int(dd)}</td><td className="n num">{int(dg)}</td></tr>
          <tr><th scope="row">Granted</th><td className="n num">{int(gd)}</td><td className="n num">{int(gg)}</td></tr>
        </tbody>
      </table>
    </Scroll>
  );
}

export function BenchmarkPanel({ doc }: { doc: Experiments }) {
  const b: Benchmark = doc.benchmark;
  const { cohort, design, selection, replay } = b;
  const champion = b.models.find((m) => m.id === selection.champion)!;
  const runner = b.models.find((m) => m.id === selection.runner_up)!;
  const top = b.models.find((m) => m.id === selection.ranking[0]?.model) ?? champion;
  const constant = b.models.find((m) => m.family === "constant_train_majority");
  const constantNeverSaysDenied = constant ? constant.pooled.confusion[0][0] + constant.pooled.confusion[1][0] === 0 : false;
  const baselineFolds = b.models[0]?.fold_majority_baseline_accuracy ?? [];
  const baselineMean = baselineFolds.length ? baselineFolds.reduce((a, c) => a + c, 0) / baselineFolds.length : null;
  const [armId, setArmId] = useState(champion.id);
  const shown = b.models.find((m) => m.id === armId) ?? champion;
  const withBins = b.models.filter((m) => m.reliability.some((r) => r.n > 0));
  const diag = b.diagnostics;
  return (
    <div className="benchmark-layout space-y-8">
      <Card data-reveal className="benchmark-context border-accent bg-accent-soft/40" aria-label="What this benchmark does and does not show">
        <div className="benchmark-context-layout">
          <div className="min-w-0">
            <p className="text-sm font-medium">{b.lead}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Chip tone="info" wrap>{b.evaluation_label}</Chip>
              <Chip tone="pending">Agreement with source labels</Chip>
              <Chip tone="pending">Probabilities uncalibrated</Chip>
              <Chip tone="passed">Saved pipelines reload and replay</Chip>
            </div>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">
              {b.limits.map((l) => <li key={l}>{l}</li>)}
            </ul>
          </div>
        </div>
      </Card>

      <div className="benchmark-stats grid grid-cols-1 border-y border-border sm:grid-cols-2 xl:grid-cols-4">
        <div data-reveal className="benchmark-stat min-w-0 p-4"><p className="text-xs font-medium text-muted-ink">Records admitted</p><p className="num mt-2 text-2xl font-semibold text-heading">{int(cohort.rows_admitted)}</p><p className="mt-2 text-sm text-muted-ink">of {int(cohort.rows_in_table)} in the project table; {int(cohort.label_counts.granted)} granted, {int(cohort.label_counts.denied)} denied</p></div>
        <div data-reveal className="benchmark-stat min-w-0 p-4"><p className="text-xs font-medium text-muted-ink">Groups of identical input</p><p className="num mt-2 text-2xl font-semibold text-heading">{int(cohort.groups)}</p><p className="mt-2 text-sm text-muted-ink">kept whole inside one fold; {cohort.conflicting_label_groups} groups with conflicting labels</p></div>
        <div data-reveal className="benchmark-stat min-w-0 p-4"><p className="text-xs font-medium text-muted-ink">Left out as unusable targets</p><p className="num mt-2 text-2xl font-semibold text-heading">{int(cohort.excluded[0]?.n ?? 0)}</p><p className="mt-2 text-sm text-muted-ink">{cohort.excluded[0]?.label}</p></div>
        <div data-reveal className="benchmark-stat min-w-0 p-4"><p className="text-xs font-medium text-muted-ink">Masked summaries still holding a decision word</p><p className="num mt-2 text-2xl font-semibold text-heading">{int(cohort.masked_rows_with_decision_word)}</p><p className="mt-2 text-sm text-muted-ink">of {int(cohort.rows_admitted)}. Masking does not make the input facts-only</p></div>
      </div>

      <Card data-reveal className="experiment-section">
        <h2 className="text-lg">The three fixed models</h2>
        <p className="mt-1 text-sm text-muted-ink">No hyperparameter search was run: these three configurations are the whole comparison.</p>
        <ul className="mt-3 list-none space-y-2 p-0 text-sm">
          {b.models.map((m) => <li key={m.id}><span className="font-medium">{m.label}.</span> {m.description}</li>)}
        </ul>
      </Card>

      <ChartFrame
        title="Macro-F1 on each held-out fold"
        summary={<>{design.n_splits} stratified, grouped folds. {top.id === champion.id
          ? <>{champion.label} has the highest fold mean ({num(champion.mean_macro_f1, 3)}), {signed(champion.mean_macro_f1 - runner.mean_macro_f1, 4)} over {runner.label}.</>
          : <>{top.label} has the highest fold mean ({num(top.mean_macro_f1, 3)}); {champion.label} ({num(champion.mean_macro_f1, 3)}) is within the tie tolerance and is chosen as the simpler model.</>}
          {" "}The spread across folds is variation, not a confidence interval.</>}
        note={<>Dots: one per fold. Orange tick: the mean of the five folds, which is the selection metric. Line: lowest to highest fold. {design.primary_metric}.</>}
        table={
          <DataTable caption="Macro-F1 by fold" rowKey={(m) => m.id} rows={b.models}
            columns={[
              { key: "m", label: "Model", render: (m) => m.label },
              ...[0, 1, 2, 3, 4].map((k) => ({ key: `f${k}`, label: `Fold ${k + 1}`, align: "n" as const, render: (m: ExperimentModel) => num(m.fold_macro_f1[k], 3), sort: (m: ExperimentModel) => m.fold_macro_f1[k] })),
              { key: "mean", label: "Mean", align: "n" as const, render: (m) => num(m.mean_macro_f1, 3), sort: (m) => m.mean_macro_f1 },
              { key: "sd", label: "Standard deviation across folds", align: "n" as const, render: (m) => num(m.sd_macro_f1, 3), sort: (m) => m.sd_macro_f1 },
            ]} />
        }
      >
        <FoldDots models={b.models} champion={champion.id} />
      </ChartFrame>

      <Card data-reveal className="experiment-section">
        <h2 className="text-lg">Fold means: the three fixed models</h2>
        <p className="mt-1 text-sm text-muted-ink">Each number is the equal-weight average of five per-fold scores. This is the table the champion rule reads.</p>
        <div className="mt-3">
          <DataTable caption="Fold means and range across the five folds" rowKey={(m) => m.id} rows={b.models}
            columns={[
              { key: "m", label: "Model", render: (m) => <span className="font-medium">{m.label}</span>, sort: (m) => m.label },
              { key: "f1", label: "Mean macro-F1", align: "n", render: (m) => num(m.mean_macro_f1, 3), sort: (m) => m.mean_macro_f1 },
              { key: "rng", label: "Lowest to highest fold (variation)", align: "n", render: (m) => `${num(m.min_macro_f1, 3)} to ${num(m.max_macro_f1, 3)}`, sort: (m) => m.max_macro_f1 - m.min_macro_f1 },
              { key: "acc", label: "Mean accuracy", align: "n", render: (m) => num(m.mean_accuracy, 3), sort: (m) => m.mean_accuracy },
              { key: "br", label: "Mean Brier (lower is better)", align: "n", render: (m) => num(m.mean_brier, 3), sort: (m) => m.mean_brier },
              { key: "ll", label: "Mean log loss (lower is better)", align: "n", render: (m) => num(m.mean_log_loss, 3), sort: (m) => m.mean_log_loss },
            ]} />
        </div>
        {baselineMean !== null && (
          <p className="mt-3 text-sm">Majority-class baseline, the same for every model: answering each held-out fold with its training folds' more common class gives a mean accuracy of <span className="num">{num(baselineMean, 3)}</span>.</p>
        )}
        <p className="mt-3 text-xs text-muted-ink">{doc.benchmark.reading_notes[1]} Probability scores are for the probabilities as fitted, with no recalibration step.</p>
      </Card>

      <Card data-reveal className="experiment-section">
        <h2 className="text-lg">Combined out-of-fold results</h2>
        <p className="mt-1 text-sm text-muted-ink">{doc.benchmark.reading_notes[0]}</p>
        <div className="mt-3">
          <DataTable caption="Combined out-of-fold scores, every record held out once" rowKey={(m) => m.id} rows={b.models}
            columns={[
              { key: "m", label: "Model", render: (m) => <span className="font-medium">{m.label}</span> },
              { key: "f1", label: "Macro-F1", align: "n", render: (m) => num(m.pooled.macro_f1, 3), sort: (m) => m.pooled.macro_f1 },
              { key: "acc", label: "Accuracy", align: "n", render: (m) => num(m.pooled.accuracy, 3), sort: (m) => m.pooled.accuracy },
              { key: "dp", label: "Denied: precision / recall / F1", align: "n", render: (m) => `${num(m.pooled.per_class.denied.precision, 2)} / ${num(m.pooled.per_class.denied.recall, 2)} / ${num(m.pooled.per_class.denied.f1, 2)}` },
              { key: "gp", label: "Granted: precision / recall / F1", align: "n", render: (m) => `${num(m.pooled.per_class.granted.precision, 2)} / ${num(m.pooled.per_class.granted.recall, 2)} / ${num(m.pooled.per_class.granted.f1, 2)}` },
              { key: "br", label: "Brier", align: "n", render: (m) => num(m.pooled.brier, 3), sort: (m) => m.pooled.brier },
              { key: "ll", label: "Log loss", align: "n", render: (m) => num(m.pooled.log_loss, 3), sort: (m) => m.pooled.log_loss },
            ]} />
        </div>
        {constant && (
          <p className="mt-3 text-sm">{constantNeverSaysDenied ? "The constant model never answers “denied”: its denied precision is undefined, because it never says “denied”, and is counted as zero by the scoring convention; its denied recall and F1 are zero." : ""}The constant model's macro-F1 of {num(constant.pooled.macro_f1, 3)} is what answering with the training folds' more common class alone is worth here.</p>
        )}
        <h3 className="mt-5 text-base font-semibold">Confusion matrices</h3>
        <p className="mt-1 text-sm text-muted-ink">Rows are the source label; columns are what the model says. Counts of the {int(champion.pooled.n)} held-out records.</p>
        <div className="mt-3 grid grid-cols-1 gap-4 lg:grid-cols-3">
          {b.models.map((m) => <Confusion key={m.id} m={m} />)}
        </div>
      </Card>

      <Card data-reveal className="experiment-section" aria-label="Provisional champion">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-lg">Provisional champion: {champion.label}</h2>
          <Chip tone="pending">Provisional</Chip>
        </div>
        <p className="mt-2 text-sm">{selection.caveat}</p>
        <dl className="mt-3 grid grid-cols-1 gap-x-6 gap-y-1 text-sm sm:grid-cols-[16rem_1fr]">
          <dt className="font-medium">Lead over {runner.label}</dt>
          <dd className="num">{signed(selection.margin_over_runner_up, 5)} mean fold macro-F1</dd>
          <dt className="font-medium">Per-fold differences</dt>
          <dd className="num">{selection.per_fold_differences.map((d) => signed(d, 3)).join(", ")} ({selection.folds_favouring_champion} of {design.n_splits} folds favour the champion)</dd>
          <dt className="font-medium">Champion's own spread across folds</dt>
          <dd className="num">standard deviation {num(selection.champion_fold_sd, 3)}</dd>
          <dt className="font-medium">Rule, fixed before the run</dt>
          <dd>{design.selection_rule}</dd>
        </dl>
      </Card>

      <ChartFrame
        title="Do the stated probabilities match what happened?"
        summary={<>Shown: {shown.label}. Brier score {num(shown.pooled.brier, 3)} and log loss {num(shown.pooled.log_loss, 3)} on the {int(shown.pooled.n)} combined out-of-fold records. These probabilities are uncalibrated: no calibration step was fitted. Dots on the dashed diagonal mean stated confidence matched the observed rate.</>}
        note="Dot size shows how many records fell in the bin. Choose another model to compare."
        table={
          <DataTable caption={`Reliability bins, ${shown.label}`} rowKey={(r) => String(r.bin)} rows={shown.reliability.filter((r) => r.n > 0)}
            columns={[
              { key: "b", label: "Bin", align: "n", render: (r) => r.bin + 1 },
              { key: "n", label: "Records", align: "n", render: (r) => r.n },
              { key: "c", label: "Stated confidence", align: "n", render: (r) => pct(r.mean_stated, 1) },
              { key: "o", label: "Share granted", align: "n", render: (r) => pct(r.observed_granted, 1) },
            ]} />
        }
      >
        <label className="mb-3 block text-sm">
          <span className="mr-2 font-medium">Model</span>
          <select value={armId} onChange={(e) => setArmId(e.target.value)} className="min-h-11 max-w-full rounded-md border border-border-strong bg-card px-3">
            {withBins.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
          </select>
        </label>
        <ReliabilityDiagram arm={asArm(shown)} label={`${shown.label}, uncalibrated, combined out-of-fold`} />
      </ChartFrame>

      <Card data-reveal className="experiment-section">
        <h2 className="text-lg">Saved pipelines, reload and replay</h2>
        <div className="mt-2 flex flex-wrap gap-2">
          <Chip tone={replay.fold_pipelines_match ? "passed" : "failed"} wrap>{replay.fold_pipelines_checked} fold pipelines reproduce their held-out output</Chip>
          <Chip tone={replay.final_pipeline_match ? "passed" : "failed"} wrap>Final refit reproduces its own recorded batch</Chip>
        </div>
        <p className="mt-3 text-sm">{replay.note}</p>
        <p className="mt-2 text-sm text-muted-ink">{replay.contract} Largest probability difference observed: {replay.max_abs_probability_difference}.</p>
        <p className="mt-2 text-sm text-muted-ink">Final refit of {b.models.find((m) => m.id === b.final_refit.model)?.label}: {num(b.final_refit.fit_seconds, 2)} s to fit on {int(b.final_refit.rows)} records. {b.final_refit.note}</p>
        <p className="mt-2 text-xs text-muted-ink">Timings are single-machine wall-clock measurements on CPU, not guarantees: per-fold means are {b.models.map((m) => `${m.label} ${num(m.timing.mean_fit_seconds, 3)} s to fit and ${num(m.timing.mean_scoring_seconds_per_fold, 3)} s to score a fold`).join("; ")}.</p>
      </Card>

      <details data-reveal className="experiment-disclosure border-t border-border py-5">
        <summary className="cursor-pointer text-base font-semibold">Design, folds and leakage diagnostics</summary>
        <p className="mt-3 text-sm">{design.scheme} Seed {design.seed}. Fold sizes below; every record is held out exactly once and no group appears on both sides of a fold.</p>
        <div className="mt-3">
          <DataTable caption="Fold sizes and class counts" rowKey={(f) => String(f.fold)} rows={design.folds}
            columns={[
              { key: "f", label: "Fold", align: "n", render: (f) => f.fold + 1 },
              { key: "tr", label: "Training records", align: "n", render: (f) => int(f.n_train) },
              { key: "he", label: "Held-out records", align: "n", render: (f) => int(f.n_heldout) },
              { key: "g", label: "Held-out groups", align: "n", render: (f) => int(f.groups_heldout) },
              { key: "d", label: "Held-out denied", align: "n", render: (f) => int(f.denied) },
              { key: "gr", label: "Held-out granted", align: "n", render: (f) => int(f.granted) },
            ]} />
        </div>
        <h3 className="mt-5 text-base font-semibold">Steps</h3>
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm">{design.steps.map((s) => <li key={s}>{s}</li>)}</ol>
        <h3 className="mt-5 text-base font-semibold">Diagnostics that did not change any fold</h3>
        <ul className="mt-2 list-disc space-y-2 pl-5 text-sm">
          <li>Nearest-record similarity: {int(diag.near_duplicate.held_out_cases_at_or_above)} held-out records at or above {diag.near_duplicate.threshold}; the highest was {num(diag.near_duplicate.highest_similarity, 3)}. {diag.near_duplicate.note}</li>
          <li>Shared metadata: {int(diag.shared_metadata.cases_with_title_mate_in_other_fold)} records share a title and {int(diag.shared_metadata.cases_with_name_mate_in_other_fold)} share a party name with a record in another fold. {diag.shared_metadata.note}</li>
          <li>Token-level groups: {diag.token_level_groups.additional_merges} extra merges and {diag.token_level_groups.groups_spanning_folds} merged groups spanning folds. {diag.token_level_groups.note}</li>
          <li>Decision wording among the model's strongest word cues: {diag.decision_wording_among_strongest_terms.found} of {diag.decision_wording_among_strongest_terms.checked}{diag.decision_wording_among_strongest_terms.terms.length ? ` (${diag.decision_wording_among_strongest_terms.terms.map((t) => `“${t}”`).join(", ")})` : ""}. {diag.decision_wording_among_strongest_terms.note}</li>
        </ul>
        <h3 className="mt-5 text-base font-semibold">Not available in this benchmark</h3>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">{b.not_available.map((n) => <li key={n}>{n}</li>)}</ul>
      </details>
    </div>
  );
}
