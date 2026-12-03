import { TriangleAlert } from "lucide-react";
import { useData } from "../data";
import { Card, ChartFrame, Chip, DataTable, PageHeader } from "../components/ui";
import { AdjustedRates } from "../components/charts/AdjustedRates";
import { int, num, pct, signed } from "../lib/format";
import type { LargerCourt } from "../types";

const yearInterval = (c: LargerCourt) =>
  c.cluster_ci_low === undefined || c.cluster_ci_high === undefined ? "not available" : `${pct(c.cluster_ci_low, 1)} to ${pct(c.cluster_ci_high, 1)}`;

export function LargerView() {
  const { bundle } = useData();
  const lg = bundle.larger;
  if (!lg)
    return (
      <>
        <PageHeader title="Larger data set" lead="This build does not include the larger data set." />
      </>
    );
  const { ladder } = lg;
  const low = lg.courts[lg.courts.length - 1];
  const high = lg.courts[0];
  return (
    <>
      <PageHeader
        title="Larger data set"
        lead={<>A first look at {int(lg.n_eligible)} decided High Court bail orders from {lg.courts.length} courts, taken from the open AWS High Court Judgments release. It describes recorded and rule-recovered outcomes. It is not part of the pre-registered audit.</>}
      />

      <Card data-reveal className="mb-6 flex gap-3 border-accent bg-accent-soft/40" aria-label="What this page does and does not show">
        <TriangleAlert className="mt-0.5 shrink-0 text-accent" size={20} aria-hidden />
        <p className="text-sm"><strong>Read this first.</strong> {lg.label} No court is called inconsistent here, and nothing on this page describes an individual matter.</p>
      </Card>

      <div className="mb-8">
        <ChartFrame
          title="Grant rate by court, adjusted for offense type and bail type"
          summary={<>After matching on offense type and bail type, adjusted grant rates run from {pct(low.adjusted_rate, 1)} ({low.name}) to {pct(high.adjusted_rate, 1)} ({high.name}). The gap between the highest and lowest is {(lg.spread.point * 100).toFixed(1)} points (interval {(lg.spread.ci_low * 100).toFixed(1)} to {(lg.spread.ci_high * 100).toFixed(1)}).{lg.cluster && <> If whole decision years are allowed to vary, the interval for the gap widens to {(lg.cluster.ci_low * 100).toFixed(1)} to {(lg.cluster.ci_high * 100).toFixed(1)} points; this is indicative only, with as few as {lg.cluster.min_clusters} years per court.</>}</>}
          note={`Only the ${lg.support.used} of ${lg.support.total} offense-type and bail-type groups that every court has at least 5 orders in are used, so courts are compared like for like. The share of each court's orders inside those groups is shown beside each row. The 95% interval treats every order as an independent draw; the year-resampled interval lets whole decision years vary and is wider.`}
          table={
            <DataTable
              caption="Adjusted and crude grant rate by court"
              rowKey={(r) => r.name}
              rows={lg.courts}
              columns={[
                { key: "n", label: "Court", render: (r) => r.name, sort: (r) => r.name },
                { key: "c", label: "Orders", align: "n", render: (r) => int(r.n), sort: (r) => r.n },
                { key: "s", label: "In comparison", align: "n", render: (r) => pct(r.share_in_support), sort: (r) => r.share_in_support },
                { key: "k", label: "Crude", align: "n", render: (r) => pct(r.crude_rate, 1), sort: (r) => r.crude_rate },
                { key: "a", label: "Adjusted", align: "n", render: (r) => pct(r.adjusted_rate, 1), sort: (r) => r.adjusted_rate },
                { key: "i", label: "95% interval", align: "n", render: (r) => `${pct(r.ci_low, 1)} to ${pct(r.ci_high, 1)}` },
                ...(lg.courts.every((c) => c.labelled_share !== undefined) ? [{ key: "l", label: "Orders with a recorded or rule-recovered outcome", align: "n" as const, render: (r: LargerCourt) => pct(r.labelled_share ?? 0), sort: (r: LargerCourt) => r.labelled_share ?? 0 }] : []),
                ...(lg.cluster ? [{ key: "y", label: "Year-resampled interval", align: "n" as const, render: (r: LargerCourt) => yearInterval(r) }] : []),
              ]}
            />
          }
        >
          <AdjustedRates courts={lg.courts} />
        </ChartFrame>
      </div>

      {lg.sensitivity && (
        <Card data-reveal className="mb-8" aria-label="Sensitivity check">
          <h2 className="text-lg">Sensitivity check: bail type read strictly</h2>
          <p className="mt-1 text-sm text-muted-ink">{lg.sensitivity.label}</p>
          <p className="mt-2 text-sm">
            The gap between the highest and lowest court is {(lg.sensitivity.spread.point * 100).toFixed(1)} points (interval {(lg.sensitivity.spread.ci_low * 100).toFixed(1)} to {(lg.sensitivity.spread.ci_high * 100).toFixed(1)}),
            using {lg.sensitivity.support.used} of {lg.sensitivity.support.total} offense-type and bail-type groups. If the main result understates Kerala's regular-bail rate, the gap in a fuller reading would sit between the two figures.
          </p>
          <div className="mt-3">
            <DataTable
              caption="Adjusted grant rate by court, strict bail-type reading"
              rowKey={(r) => r.name}
              rows={lg.sensitivity.courts}
              columns={[
                { key: "n", label: "Court", render: (r) => r.name, sort: (r) => r.name },
                { key: "c", label: "Orders", align: "n", render: (r) => int(r.n), sort: (r) => r.n },
                { key: "a", label: "Adjusted", align: "n", render: (r) => pct(r.adjusted_rate, 1), sort: (r) => r.adjusted_rate },
                { key: "i", label: "95% interval", align: "n", render: (r) => `${pct(r.ci_low, 1)} to ${pct(r.ci_high, 1)}` },
                { key: "y", label: "Year-resampled interval", align: "n", render: (r) => yearInterval(r) },
              ]}
            />
          </div>
        </Card>
      )}

      {lg.gap_variants && (
        <Card data-reveal className="mb-8" aria-label="How much the gap depends on the adjustment">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-lg">How much the gap depends on how it is adjusted</h2>
            <Chip tone="failed">Depends on the adjustment</Chip>
          </div>
          <p className="mt-1 text-sm text-muted-ink">{lg.gap_variants.label}</p>
          <p className="mt-2 text-sm">
            The headline gap is {lg.gap_variants.main_gap_points.toFixed(1)} points. Across the alternatives below it runs from {lg.gap_variants.range.low.toFixed(1)} to {lg.gap_variants.range.high.toFixed(1)} points.
            Allahabad is highest in every one. Kerala is lowest except in the two rows that change how Jharkhand's orders worded "Bail" are counted, where Jharkhand is lowest; the order of the middle courts also changes in some rows.
            Jharkhand is the weak point: counted on recorded outcomes alone its rate is far lower, so the size of the gap there rests on a wording rule.
          </p>
          <div className="mt-3">
            <DataTable
              caption="Gap between the highest and lowest court under each adjustment"
              rowKey={(r) => r.id}
              rows={lg.gap_variants.variants}
              columns={[
                { key: "l", label: "Adjustment", render: (r) => r.label },
                { key: "g", label: "Gap (points)", align: "n", render: (r) => r.gap_points.toFixed(1), sort: (r) => r.gap_points },
                { key: "h", label: "Highest", render: (r) => r.highest, sort: (r) => r.highest },
                { key: "w", label: "Lowest", render: (r) => r.lowest, sort: (r) => r.lowest },
                { key: "j", label: "Jharkhand", align: "n", render: (r) => (r.rates.Jharkhand === undefined ? "n/a" : pct(r.rates.Jharkhand, 1)), sort: (r) => r.rates.Jharkhand ?? 0 },
                { key: "o", label: "Same order as headline", render: (r) => (r.same_order_as_main ? "yes" : "no") },
              ]}
            />
          </div>
        </Card>
      )}

      {lg.population && (
        <Card data-reveal className="mb-8" aria-label="Who is counted: cancellation screening" data-population={lg.population.policy}>
          <h2 className="text-lg">Who is counted: cancellation screening</h2>
          <p className="mt-1 text-sm text-muted-ink">{lg.population.description}</p>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
            {lg.population.limits.map((t) => <li key={t}>{t}</li>)}
          </ul>
          <p className="mt-2 text-sm">
            In the main figures, {int(lg.population.excluded.bail_cancellation_case ?? 0)} orders were left out for a cancellation cue in the heading and {int(lg.population.excluded.bail_cancellation_unknown ?? 0)} because the heading could not be read.
            The three readings below are different populations, not equivalent ones; the gap is shown for each so the effect of the choice is visible.
          </p>
          <div className="mt-3">
            <DataTable
              caption="Orders counted and the court gap under each reading of the cancellation question"
              rowKey={(r) => r.key}
              rows={lg.population.readings}
              columns={[
                { key: "l", label: "Reading", render: (r) => r.label },
                { key: "n", label: "Orders", align: "n", render: (r) => int(r.n), sort: (r) => r.n },
                { key: "g", label: "Gap (points)", align: "n", render: (r) => r.gap_points.toFixed(1), sort: (r) => r.gap_points },
              ]}
            />
          </div>
          <div className="mt-3">
            <DataTable
              caption="Orders counted per court under each reading"
              rowKey={(r) => r.name}
              rows={lg.population.by_court}
              columns={[
                { key: "n", label: "Court", render: (r) => r.name, sort: (r) => r.name },
                { key: "e", label: "Earlier assumption", align: "n", render: (r) => int(r.earlier), sort: (r) => r.earlier },
                { key: "s", label: "Main figures", align: "n", render: (r) => int(r.screened), sort: (r) => r.screened },
                { key: "u", label: "Including unreadable headings", align: "n", render: (r) => int(r.includes_unknown), sort: (r) => r.includes_unknown },
              ]}
            />
          </div>
        </Card>
      )}

      {lg.reread && (
        <Card data-reveal className="mb-8" aria-label="Section-reader fix">
          <h2 className="text-lg">Section-reader fix: effect on the comparison</h2>
          <p className="mt-1 text-sm text-muted-ink">{lg.reread.label}</p>
          <p className="mt-2 text-sm">
            The gap moved from {lg.reread.gap.main_before.toFixed(1)} to {lg.reread.gap.main_after.toFixed(1)} points ({signed(lg.reread.gap.main_after - lg.reread.gap.main_before, 2)}); with Kerala's bail type read strictly, from {lg.reread.gap.strict_before.toFixed(1)} to {lg.reread.gap.strict_after.toFixed(1)} ({signed(lg.reread.gap.strict_after - lg.reread.gap.strict_before, 2)}).
            {Math.abs(lg.reread.gap.main_after - lg.reread.gap.main_before) < lg.reread.line_points && Math.abs(lg.reread.gap.strict_after - lg.reread.gap.strict_before) < lg.reread.line_points
              ? <>Both changes are under the {lg.reread.line_points.toFixed(1)}-point line fixed in advance. That line only judged whether the headline was stable. </>
              : <>At least one change is over the {lg.reread.line_points.toFixed(1)}-point line fixed in advance. </>}
            The figures above use the corrected reader. The earlier figures are kept here as the record of the change.
          </p>
          <div className="mt-3">
            <DataTable
              caption="Share of each court's orders with an offense category, before and after the fix"
              rowKey={(r) => r.name}
              rows={lg.reread.coverage}
              columns={[
                { key: "n", label: "Court", render: (r) => r.name, sort: (r) => r.name },
                { key: "b", label: "Before", align: "n", render: (r) => pct(r.before, 1), sort: (r) => r.before },
                { key: "a", label: "After", align: "n", render: (r) => pct(r.after, 1), sort: (r) => r.after },
                { key: "g", label: "Orders gained", align: "n", render: (r) => int(r.gained), sort: (r) => r.gained },
              ]}
            />
          </div>
        </Card>
      )}

      {lg.wider && (
        <Card data-reveal className="mb-8 border-accent" aria-label="All eight courts, not comparable">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-lg">All courts that passed the label check: not comparable</h2>
            <Chip tone="failed">Do not compare</Chip>
          </div>
          <p className="mt-1 text-sm">{lg.wider.label}</p>
          <p className="mt-2 text-sm text-muted-ink">
            Adjusted rates here run from {pct(lg.wider.courts[lg.wider.courts.length - 1].adjusted_rate, 1)} ({lg.wider.courts[lg.wider.courts.length - 1].name}) to {pct(lg.wider.courts[0].adjusted_rate, 1)} ({lg.wider.courts[0].name}) on {int(lg.wider.n_eligible)} orders,
            a gap of {(lg.wider.spread.point * 100).toFixed(1)} points (interval {(lg.wider.spread.ci_low * 100).toFixed(1)} to {(lg.wider.spread.ci_high * 100).toFixed(1)}){lg.wider.cluster ? `; ${(lg.wider.cluster.ci_low * 100).toFixed(1)} to ${(lg.wider.cluster.ci_high * 100).toFixed(1)} if whole decision years vary` : ""}.
            {lg.wider.min_labelled_share !== null && <> In the court with the fewest, only {pct(lg.wider.min_labelled_share)} of orders carry a recorded outcome.</>}
          </p>
          <div className="mt-3">
            <DataTable
              caption="Adjusted grant rate and share of orders with a recorded outcome, by court"
              rowKey={(r) => r.name}
              rows={lg.wider.courts}
              columns={[
                { key: "n", label: "Court", render: (r) => r.name, sort: (r) => r.name },
                { key: "c", label: "Orders", align: "n", render: (r) => int(r.n), sort: (r) => r.n },
                { key: "a", label: "Adjusted", align: "n", render: (r) => pct(r.adjusted_rate, 1), sort: (r) => r.adjusted_rate },
                { key: "i", label: "95% interval", align: "n", render: (r) => `${pct(r.ci_low, 1)} to ${pct(r.ci_high, 1)}` },
                { key: "l", label: "Orders with a recorded outcome", align: "n", render: (r) => pct(r.labelled_share ?? 0), sort: (r) => r.labelled_share ?? 0 },
              ]}
            />
          </div>
          {lg.selection && (
            <div className="mt-6 border-t border-border pt-4" aria-label="Selection check">
              <div className="flex flex-wrap items-center gap-3">
                <h3 className="text-base font-semibold">What the orders without a recorded outcome look like</h3>
                {lg.selection.indicative_only && <Chip tone="failed">Indicative only</Chip>}
              </div>
              <p className="mt-1 text-sm text-muted-ink">{lg.selection.label}</p>
              <p className="mt-2 text-sm">
                Counting those orders moves some courts a long way, in both directions, so the rates above should not be read as court-level grant rates.
                The gap between the highest and lowest crude rate is {(lg.selection.spread.labelled_only * 100).toFixed(1)} points on orders with a recorded outcome and {(lg.selection.spread.corrected * 100).toFixed(1)} points once the sampled orders are counted
                {lg.selection.spread.corrected > lg.selection.spread.labelled_only / 2 ? ": still wide, so missing outcomes alone do not explain it." : ": less than half as wide, so missing outcomes explain much of it."}{" "}
                A second model reader agreed on {lg.selection.second_reader.agree} of {lg.selection.second_reader.n} re-read orders.
              </p>
              <div className="mt-3">
                <DataTable
                  caption="Crude grant rate with and without the orders that have no recorded outcome, by court"
                  rowKey={(r) => r.name}
                  rows={lg.selection.courts}
                  columns={[
                    { key: "n", label: "Court", render: (r) => r.name, sort: (r) => r.name },
                    { key: "u", label: "Orders without a recorded outcome", align: "n", render: (r) => int(r.unrecorded), sort: (r) => r.unrecorded },
                    { key: "d", label: "Of those, grant or deny (sample)", align: "n", render: (r) => `${pct(r.decided_share)} of ${r.n_sample}`, sort: (r) => r.decided_share },
                    { key: "o", label: "Recorded orders only", align: "n", render: (r) => pct(r.labelled_only_rate, 1), sort: (r) => r.labelled_only_rate },
                    { key: "c", label: "With the sampled orders counted", align: "n", render: (r) => pct(r.corrected_rate, 1), sort: (r) => r.corrected_rate },
                    { key: "i", label: "95% interval", align: "n", render: (r) => `${pct(r.ci_low, 1)} to ${pct(r.ci_high, 1)}` },
                  ]}
                />
              </div>
            </div>
          )}
        </Card>
      )}

      <div className="mb-8 grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card data-reveal>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-lg">Does the text of an order add anything?</h2>
            <Chip tone={ladder.claim_allowed ? "passed" : "failed"}>{ladder.claim_allowed ? "Assessed as valid evidence" : "Not valid evidence"}</Chip>
          </div>
          <p className="mt-1 text-sm text-muted-ink">{ladder.note}</p>
          <p className="mt-1 text-sm text-muted-ink">{ladder.verdict}</p>
          <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm" aria-label="The three verdicts">
            <dt className="font-medium">Numerical bar</dt><dd>{ladder.numerical_gate ? "met (a score, not a finding)" : "not met"}</dd>
            <dt className="font-medium">Evaluation valid</dt><dd>{ladder.data_validity_gate === null ? "not assessed" : ladder.data_validity_gate ? "yes" : "no"}</dd>
            <dt className="font-medium">Claim allowed</dt><dd>{ladder.claim_allowed ? "yes" : "no"}</dd>
          </dl>
          {ladder.validity_reasons.length > 0 && (
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
              {ladder.validity_reasons.map((r) => <li key={r}>{r}</li>)}
            </ul>
          )}
          <p className="mt-2 text-sm">
            Adding the start of the order text raised macro-F1 by {signed(ladder.macro_f1_gain.difference, 2)} (interval {signed(ladder.macro_f1_gain.ci_low, 2)} to {signed(ladder.macro_f1_gain.ci_high, 2)}) on {int(ladder.n_test)} held-out orders.
            {!ladder.claim_allowed && " These are the scores as measured. They do not show that the facts of an order drive its outcome."}
          </p>
        </Card>
        <Card data-reveal>
          <h2 className="text-lg">Test scores on held-out orders</h2>
          <div className="mt-3">
            <DataTable
              caption="Classifier comparison"
              rowKey={(r) => r.key}
              rows={ladder.models}
              columns={[
                { key: "m", label: "Input used", render: (r) => r.label },
                { key: "f", label: "Macro-F1", align: "n", render: (r) => num(r.macro_f1), sort: (r) => r.macro_f1 },
                { key: "b", label: "Brier score", align: "n", render: (r) => num(r.brier), sort: (r) => r.brier },
                { key: "e", label: "Calibration error", align: "n", render: (r) => num(r.ece), sort: (r) => r.ece },
              ]}
            />
          </div>
        </Card>
      </div>

      <Card data-reveal>
        <h2 className="text-lg">Caveats</h2>
        <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm">
          {lg.caveats.map((c) => <li key={c}>{c}</li>)}
        </ul>
      </Card>
    </>
  );
}
