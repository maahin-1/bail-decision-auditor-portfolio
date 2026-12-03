import { Link } from "react-router-dom";
import { ArrowRight, TriangleAlert } from "lucide-react";
import { useData } from "../data";
import { Card, ChartFrame, DataTable, PageHeader, Stat, regionTone, Chip } from "../components/ui";
import { DivergingBars } from "../components/charts/DivergingBars";
import { int, pp } from "../lib/format";

const LINKS = [
  { to: "/reliability", title: "Reliability", body: "How far the checks behind these results can be trusted, including the ones that failed." },
  { to: "/groups", title: "Groups", body: "Grant rates by offense type and bail type, with intervals." },
  { to: "/lookup", title: "Precedent lookup", body: "Pick an offense category, court and custody band to see comparable decided cases." },
  { to: "/external", title: "External check", body: "The same audit on a larger third-party copy of High Court data." },
];

export function Overview() {
  const { bundle } = useData();
  const { overview, findings, regions, external, reliability, larger, orders, lookup } = bundle;
  const signals = findings.flagged.filter((r) => r.status === "sensitive");
  const decision = reliability.decision;
  const laya = decision.arms.find((a) => a.arm === "laya_ft" && a.form === "val_platt");
  const base = decision.arms.find((a) => a.arm === decision.baseline_arm && a.form === "raw");
  const anyMet = Object.values(decision.bar_verdicts).some((v) => v === "passes");
  const items = regions.chart.map((r) => ({
    key: r.name, name: r.name, n: r.n, diff: r.diff_pp, status: r.status,
    statusLabel: regions.tested.find((t) => t.name === r.name)?.status_short ?? r.status,
    href: `/regions/${regions.tested.find((t) => t.name === r.name)?.slug}`,
  }));
  return (
    <>
      <PageHeader title="Do similar bail cases get different outcomes in different courts?" lead={overview.headline}>
        <p className="mt-3 text-sm text-muted-ink">
          A research audit of {overview.total} decided cases. It describes patterns across cases that are already decided.
          It does not estimate what will happen in any matter.
        </p>
      </PageHeader>

      <Card data-reveal className="overview-feature mb-6 border-primary bg-info-soft/40" aria-label="Technical case study">
        <div className="overview-feature-copy">
          <p className="text-sm font-medium text-primary">Technical case study</p>
          <h2 className="mt-1 text-lg">From noisy court records to a reproducible legal-NLP evaluation</h2>
          <p className="mt-1 text-sm text-muted-ink">How this research pipeline was built, what its models measured, which claims failed their checks, and what none of it shows. The research pages below stay as they are.</p>
          <div className="mt-3 flex flex-wrap gap-3">
            <Link to="/case-study" className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-white no-underline hover:text-white">Read the case study <ArrowRight size={16} aria-hidden /></Link>
            {bundle.experiments && <Link to="/experiments" className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-primary px-4 text-sm font-semibold text-primary no-underline hover:bg-muted">Inspect ML experiments <ArrowRight size={16} aria-hidden /></Link>}
          </div>
        </div>
      </Card>

      <Card data-reveal className="mb-6 flex gap-3 border-accent bg-accent-soft/40" aria-label="What this result does and does not show">
        <TriangleAlert className="mt-0.5 shrink-0 text-accent" size={20} aria-hidden />
        <p className="text-sm"><strong>Read this first.</strong> {overview.limit}</p>
      </Card>

      <div className="overview-stats mb-8 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Headline findings" value={overview.n_robust} note={overview.n_robust === 0 ? "None met the standard" : "Met the standard"} tone={overview.n_robust === 0 ? "none" : "headline"} />
        <Stat label="Signals not confirmed" value={signals.length} note={signals.length ? signals.map((s) => s.name).join(", ") : "None"} tone={signals.length ? "signal" : "none"} />
        <Stat label="Outcome labels, external data" value={`${external.label.correct} of ${external.label.n}`} note={external.label.passed ? "Passed" : `Needs ${external.label.min_correct}: headlines blocked`} tone={external.label.passed ? "passed" : "failed"} />
        <Stat label="Open decision model (Brier)" value={laya ? laya.brier.toFixed(3) : "n/a"} note={`${base ? `Baseline ${base.brier.toFixed(3)}: ` : ""}${anyMet ? "met the bar" : "no improvement"}`} tone={anyMet ? "passed" : "failed"} />
      </div>

      <div className="mb-8">
        <ChartFrame
          title="Grant rate against what comparable cases elsewhere would suggest"
          summary={<>Each bar is a region: observed minus expected grant rate, after matching on offense type and bail type. {findings.n_robust === 0 ? "No region met the headline standard." : ""} Select a region for the detail.</>}
          note={`Regions with fewer than ${regions.min_cases} eligible cases are not tested. Hatched bars are within what chance and the checks allow.`}
          table={
            <DataTable
              caption="Observed and expected grant rate by region"
              rowKey={(r) => r.name}
              rows={regions.chart}
              initialSort={{ key: "diff", dir: "asc" }}
              columns={[
                { key: "name", label: "Region", render: (r) => r.name, sort: (r) => r.name },
                { key: "n", label: "Cases", align: "n", render: (r) => r.n, sort: (r) => r.n },
                { key: "obs", label: "Observed", align: "n", render: (r) => `${(r.observed_rate * 100).toFixed(1)}%`, sort: (r) => r.observed_rate },
                { key: "exp", label: "Expected", align: "n", render: (r) => `${(r.expected_rate * 100).toFixed(1)}%`, sort: (r) => r.expected_rate },
                { key: "diff", label: "Gap", align: "n", render: (r) => pp(r.diff_pp), sort: (r) => r.diff_pp },
                { key: "status", label: "Status", render: (r) => <Chip tone={regionTone(r.status)}>{items.find((i) => i.key === r.name)?.statusLabel}</Chip>, sort: (r) => r.status },
              ]}
            />
          }
        >
          <DivergingBars items={items} />
        </ChartFrame>
      </div>

      <div className="overview-links grid grid-cols-1 gap-x-8 md:grid-cols-2">
        {[...LINKS.filter((l) => l.to !== "/lookup" || lookup), ...(orders ? [{ to: "/orders", title: "Precedent orders", body: `Find comparable decided orders among ${int(orders.n)}, with a link to each public order.` }] : []), ...(larger ? [{ to: "/larger", title: "Larger data set", body: `A first look at ${int(larger.n_eligible)} decided orders from ${larger.courts.length} High Courts. Outcome labels were checked by model readers on a sample, not by a person.` }] : [])].map((l) => (
          <Link key={l.to} to={l.to} data-reveal className="group flex items-start justify-between gap-4 border-b border-border py-5 text-ink no-underline hover:text-ink">
            <span>
              <span className="block text-base font-semibold text-heading">{l.title}</span>
              <span className="mt-1 block text-sm text-muted-ink">{l.body}</span>
            </span>
            <ArrowRight className="mt-1 shrink-0 text-primary transition-transform duration-200 group-hover:translate-x-1" size={18} aria-hidden />
          </Link>
        ))}
      </div>
    </>
  );
}
