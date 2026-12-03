import { Link, useParams } from "react-router-dom";
import { ChevronLeft } from "lucide-react";
import { useData } from "../data";
import { Card, Chip, ChartFrame, DataTable, PageHeader, Stat } from "../components/ui";
import { DotRange } from "../components/charts/DotRange";
import { int, pct } from "../lib/format";
import { NotFound } from "./NotFound";

export function GroupsView() {
  const { bundle } = useData();
  const { groups } = bundle;
  const slugOf = new Map(groups.groups.map((g) => [g.name, g.slug]));
  return (
    <>
      <PageHeader
        title="Groups"
        lead={<>A group is an offense type combined with a bail type. {groups.n_insufficient} groups had fewer than 5 cases and are not compared. Grant rates are descriptive; the region audit compares like with like.</>}
      />
      <ChartFrame
        title="Grant rate by offense type and bail type"
        summary="Each marker is the share of cases in the group where bail was granted, with its 95% interval. Wide intervals mean few cases."
        table={
          <DataTable
            caption="Groups"
            rowKey={(r) => r.group}
            rows={groups.chart}
            columns={[
              { key: "g", label: "Group", render: (r) => (slugOf.get(r.group) ? <Link to={`/groups/${slugOf.get(r.group)}`}>{r.group}</Link> : r.group), sort: (r) => r.group },
              { key: "n", label: "Cases", align: "n", render: (r) => int(r.n), sort: (r) => r.n },
              { key: "gr", label: "Granted", align: "n", render: (r) => int(r.grants), sort: (r) => r.grants },
              { key: "rate", label: "Grant rate", align: "n", render: (r) => (r.grant_rate == null ? "few cases" : pct(r.grant_rate, 1)), sort: (r) => r.grant_rate ?? -1 },
              { key: "ci", label: "95% interval", align: "n", render: (r) => (r.low == null ? "n/a" : `${pct(r.low)} to ${pct(r.high)}`) },
              { key: "reg", label: "Regions", align: "n", render: (r) => r.regions, sort: (r) => r.regions },
            ]}
          />
        }
      >
        <DotRange points={groups.chart} />
      </ChartFrame>
    </>
  );
}

export function GroupPage() {
  const { slug } = useParams();
  const { bundle } = useData();
  const group = bundle.groups.groups.find((g) => g.slug === slug);
  if (!group) return <NotFound />;
  const point = bundle.groups.chart.find((g) => g.group === group.name);
  const regionSlug = new Map(bundle.regions.tested.map((r) => [r.name, r.slug]));
  return (
    <>
      <p data-reveal className="mb-2 text-sm"><Link to="/groups" className="inline-flex items-center gap-1"><ChevronLeft size={16} aria-hidden />All groups</Link></p>
      <PageHeader title={group.name} lead={group.status_phrase + "."}>
        <div className="mt-3"><Chip tone={group.status === "ok" ? "info" : "unchecked"}>{group.status_phrase}</Chip></div>
      </PageHeader>
      <div className="mb-8 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Cases" value={group.n} />
        <Stat label="Granted" value={group.grants} />
        <Stat label="Denied" value={group.denials} />
        <Stat label="Grant rate" value={group.grant_rate} note={point?.low != null ? `95% interval ${pct(point.low)} to ${pct(point.high)}` : "too few cases"} />
      </div>
      <Card data-reveal>
        <h2 className="text-lg">Cases by region</h2>
        <div className="mt-3 max-w-lg">
          <DataTable caption="Eligible cases in this group by region" rowKey={(r) => r.name} rows={group.by_region}
            columns={[
              { key: "r", label: "Region", render: (r) => (regionSlug.get(r.name) ? <Link to={`/regions/${regionSlug.get(r.name)}`}>{r.name}</Link> : r.name), sort: (r) => r.name },
              { key: "n", label: "Cases", align: "n", render: (r) => r.n, sort: (r) => Number(r.n.replace(/,/g, "")) },
            ]} initialSort={{ key: "n", dir: "desc" }} />
        </div>
      </Card>
    </>
  );
}
