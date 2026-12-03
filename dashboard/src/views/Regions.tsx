import { Link, useParams } from "react-router-dom";
import { ChevronLeft } from "lucide-react";
import { useData } from "../data";
import { Card, Chip, ChartFrame, DataTable, PageHeader, Scroll, Stat, regionTone } from "../components/ui";
import { DivergingBars } from "../components/charts/DivergingBars";
import { pp } from "../lib/format";
import { NotFound } from "./NotFound";

export function RegionsView() {
  const { bundle } = useData();
  const { regions } = bundle;
  const bySlug = new Map(regions.tested.map((r) => [r.name, r]));
  const items = regions.chart.map((r) => ({
    key: r.name, name: r.name, n: r.n, diff: r.diff_pp, status: r.status,
    statusLabel: bySlug.get(r.name)?.status_short ?? r.status, href: `/regions/${bySlug.get(r.name)?.slug}`,
  }));
  return (
    <>
      <PageHeader
        title="Regions"
        lead={<>Each region is compared with all other regions for the same offense type and bail type. A region needs at least {regions.min_cases} eligible cases to be tested; {regions.untested.length} were too small.</>}
      />
      <ChartFrame
        title="Observed minus expected grant rate"
        summary="Left of zero: granted less often than comparable cases elsewhere. Right of zero: granted more often. Select a region for its checks."
        table={
          <DataTable
            caption="Regions tested"
            rowKey={(r) => r.name}
            rows={regions.tested}
            columns={[
              { key: "name", label: "Region", render: (r) => <Link to={`/regions/${r.slug}`}>{r.name}</Link>, sort: (r) => r.name },
              { key: "n", label: "Cases", align: "n", render: (r) => r.n, sort: (r) => Number(r.n.replace(/,/g, "")) },
              { key: "obs", label: "Observed", align: "n", render: (r) => r.observed_rate },
              { key: "exp", label: "Expected", align: "n", render: (r) => r.expected_rate },
              { key: "diff", label: "Gap", align: "n", render: (r) => r.diff, sort: (r) => parseFloat(r.diff.replace("−", "-")) },
              { key: "q", label: "Adjusted p", align: "n", render: (r) => r.q },
              { key: "status", label: "Status", render: (r) => <Chip tone={regionTone(r.status)}>{r.status_short}</Chip>, sort: (r) => r.status },
            ]}
          />
        }
      >
        <DivergingBars items={items} />
      </ChartFrame>
      {regions.untested.length > 0 && (
        <Card data-reveal className="mt-6">
          <h2 className="text-lg">Too few cases to test</h2>
          <p className="mt-1 text-sm text-muted-ink">These regions had fewer than {regions.min_cases} eligible cases, so no comparison was made. That is a data gap, not a finding.</p>
          <ul className="mt-3 flex list-none flex-wrap gap-2 p-0">
            {regions.untested.map((r) => (
              <li key={r.name}><Chip tone="unchecked">{r.name}, {r.n} cases</Chip></li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}

export function RegionPage() {
  const { slug } = useParams();
  const { bundle } = useData();
  const all = [...bundle.regions.tested, ...bundle.findings.flagged];
  const region = all.find((r) => r.slug === slug);
  if (!region) return <NotFound />;
  const detail = bundle.findings.flagged.find((r) => r.slug === slug) ?? region;
  return (
    <>
      <p data-reveal className="mb-2 text-sm"><Link to="/regions" className="inline-flex items-center gap-1"><ChevronLeft size={16} aria-hidden />All regions</Link></p>
      <PageHeader title={region.name} lead={region.sentence}>
        <div className="mt-3"><Chip tone={regionTone(region.status)}>{region.status_short}</Chip></div>
        <p className="mt-2 text-sm text-muted-ink">{region.status_phrase}</p>
      </PageHeader>

      <div className="mb-8 grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Stat label="Comparable cases" value={region.n} />
        <Stat label="Granted" value={region.observed_grants} note={region.observed_rate} />
        <Stat label="Expected granted" value={region.expected_grants} note={region.expected_rate} />
        <Stat label="Gap" value={region.diff.replace(" points", "")} note="percentage points" />
        <Stat label="Adjusted p-value" value={region.q} note={`Raw p ${region.p}`} />
      </div>

      <div className="mb-8 grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card data-reveal>
          <h2 className="text-lg">Robustness checks</h2>
          <p className="mt-1 text-sm text-muted-ink">{region.peeling}</p>
          <div className="mt-3">
            <DataTable caption="Pre-registered checks" rowKey={(r) => r.name} rows={region.checks}
              columns={[
                { key: "n", label: "Check", render: (r) => r.name },
                { key: "t", label: "Run", render: (r) => (r.tested ? "Yes" : "Too few cases") },
                { key: "q", label: "Adjusted p", align: "n", render: (r) => r.q },
                { key: "f", label: "Flagged", render: (r) => (r.tested ? (r.flagged ? "Yes" : "No") : "n/a") },
              ]} />
          </div>
        </Card>
        <Card data-reveal>
          <h2 className="text-lg">Later stress checks</h2>
          <p className="mt-1 text-sm text-muted-ink">Run after the pre-registered audit and labelled post hoc. They can raise questions; they do not change the status above.</p>
          <div className="mt-3">
            <DataTable caption="Post-hoc checks" rowKey={(r) => r.name} rows={region.stress}
              columns={[
                { key: "n", label: "Check", render: (r) => <>{r.name}<span className="block text-xs text-muted-ink">{r.kind}</span></> },
                { key: "d", label: "Gap", align: "n", render: (r) => r.diff },
                { key: "q", label: "Adjusted p", align: "n", render: (r) => r.q },
                { key: "f", label: "Flagged", render: (r) => (r.tested ? (r.flagged ? "Yes" : "No") : "n/a") },
              ]} />
          </div>
        </Card>
      </div>

      {!detail.cases && bundle.meta.public_snapshot && (
        <Card data-reveal role="status" data-record-references-removed aria-label="Record references removed">
          <h2 className="text-lg">Decided cases in this comparison</h2>
          <p className="mt-1 text-sm">This list is not part of the public snapshot. It names the individual records behind the figure, so it was removed. The counts, rates and
            checks above are unchanged.</p>
        </Card>
      )}
      {detail.cases && (
        <Card data-reveal>
          <h2 className="text-lg">Decided cases in this comparison</h2>
          <p className="mt-1 text-sm text-muted-ink">Anonymous case IDs, for checking against the source judgments. {pp(parseFloat(region.diff.replace("−", "-")))} against expected.</p>
          <Scroll label="Case references" className="mt-3 max-h-[28rem]">
            <DataTable caption="Case references" rowKey={(r) => r.case_id} rows={detail.cases}
              columns={[
                { key: "id", label: "Case ID", render: (r) => <span className="num">{r.case_id}</span>, sort: (r) => r.case_id },
                { key: "c", label: "Court", render: (r) => r.court, sort: (r) => r.court },
                { key: "y", label: "Year", align: "n", render: (r) => r.year, sort: (r) => r.year },
                { key: "g", label: "Group", render: (r) => r.group, sort: (r) => r.group },
              ]} />
          </Scroll>
        </Card>
      )}
    </>
  );
}
