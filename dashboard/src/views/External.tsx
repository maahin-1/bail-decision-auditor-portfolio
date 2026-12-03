import { useData } from "../data";
import { Card, Chip, ChartFrame, DataTable, PageHeader, regionTone } from "../components/ui";
import { DivergingBars } from "../components/charts/DivergingBars";
import { ThresholdBar } from "../components/charts/Bars";

export function ExternalView() {
  const { bundle } = useData();
  const ext = bundle.external;
  const la = ext.label;
  const byName = new Map(ext.courts.map((c) => [c.name, c]));
  const items = ext.chart.map((c) => ({ key: c.name, name: c.name, n: c.n, diff: c.diff_pp, status: c.status, statusLabel: byName.get(c.name)?.status_short ?? c.status }));
  return (
    <>
      <PageHeader
        title="External check"
        lead={<>The same kind of audit run once on a larger third-party copy of High Court bail data ({ext.total} cases, {ext.eligible} eligible). It was never part of the pre-registered audit, and the label check below comes first.</>}
      />

      <Card data-reveal className={`mb-6 ${la.passed ? "" : "border-bad"}`}>
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg">Are the outcome labels reliable?</h2>
          <Chip tone={la.passed ? "passed" : "failed"}>{la.passed ? "Passed" : "Not passed"}</Chip>
        </div>
        <p className="mt-1 text-sm text-muted-ink">
          {la.n} randomly chosen cases were read against the reasoning extracted from each judgment (read on {la.read_on}). At least {la.min_correct} had to be clearly correct.
          {ext.blocked_reason ? ` ${ext.blocked_reason}` : ""} {ext.headline}
        </p>
        <div className="mt-2 max-w-xl"><ThresholdBar correct={la.correct} arguable={la.arguable} wrong={la.wrong} n={la.n} min={la.min_correct} /></div>
      </Card>

      <div className="mb-8">
        <ChartFrame
          title="Observed minus expected grant rate by court"
          summary={`A court needs a gap of at least ${ext.min_gap} points to count as a headline finding. While the label check is not passed, no court can be reported as one.`}
          note="Hatched bars: no difference detected at the pre-set threshold. This is not evidence of consistency."
          table={
            <DataTable caption="Courts" rowKey={(r) => r.name} rows={ext.courts}
              columns={[
                { key: "n", label: "Court", render: (r) => r.name, sort: (r) => r.name },
                { key: "c", label: "Cases", align: "n", render: (r) => r.n },
                { key: "o", label: "Observed", align: "n", render: (r) => r.observed_rate },
                { key: "e", label: "Expected", align: "n", render: (r) => r.expected_rate },
                { key: "d", label: "Gap", align: "n", render: (r) => r.diff },
                { key: "q", label: "Adjusted p", align: "n", render: (r) => r.q },
                { key: "s", label: "Status", render: (r) => <Chip tone={regionTone(r.status === "robust" ? "sensitive" : r.status)}>{r.status_short}</Chip> },
                { key: "r", label: "Compared with", render: (r) => r.reference },
              ]} />
          }
        >
          <DivergingBars items={items} />
        </ChartFrame>
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card data-reveal>
          <h2 className="text-lg">Detection limit</h2>
          <p className="mt-1 text-sm text-muted-ink">With synthetic gaps planted in the real structure ({ext.trials} trials each). With no gap, a court was flagged in {ext.null_main} of trials and a headline finding in {ext.null_robust}.</p>
          <div className="mt-3">
            <DataTable caption="Chance of detecting a planted gap" rowKey={(r) => r.points} rows={ext.power}
              columns={[
                { key: "p", label: "Gap (points)", align: "n", render: (r) => r.points },
                { key: "m", label: "Flagged", align: "n", render: (r) => r.main },
                { key: "r", label: "Confirmed", align: "n", render: (r) => r.robust },
              ]} />
          </div>
        </Card>
        <Card data-reveal>
          <h2 className="text-lg">Caveats</h2>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm">
            {ext.caveats.map((c) => <li key={c}>{c}</li>)}
          </ul>
        </Card>
      </div>
    </>
  );
}
