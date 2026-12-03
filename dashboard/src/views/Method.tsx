import { useData } from "../data";
import { Card, DataTable, PageHeader, Scroll } from "../components/ui";

export function MethodView() {
  const { bundle, manifest, verified } = useData();
  const release = bundle.meta.release;
  const m = bundle.method;
  const o = bundle.overview;
  return (
    <>
      <PageHeader
        title="Method and limits"
        lead="How the audit works, what it cannot show, and where every number comes from."
      />

      <div className="mb-6 grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card data-reveal>
          <h2 className="text-lg">What this is, and is not</h2>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm">
            <li>It compares grant rates across regions for the same offense type and bail type, in decided cases, to see whether similar cases get different outcomes in different places.</li>
            <li>A signal that is flagged but not confirmed by every check is shown as a signal, not a finding.</li>
            <li>It does not estimate what will happen in any matter, and it is not legal advice. The lookup accepts only fixed choices and never a description of a case.</li>
            <li>Finding nothing does not show courts are consistent: see the detection limit on the Reliability page.</li>
          </ul>
        </Card>
        <Card data-reveal>
          <h2 className="text-lg">What the audit does not adjust for</h2>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm">
            {o.unadjusted.map((u) => <li key={u}>{u}</li>)}
          </ul>
        </Card>
      </div>

      <div className="mb-6 grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card data-reveal>
          <h2 className="text-lg">Which cases were used</h2>
          <p className="mt-1 text-sm text-muted-ink">{m.eligible} of {m.total} cases were eligible for the audit.</p>
          <div className="mt-3">
            <DataTable caption="Cases left out, and why" rowKey={(r) => r.label} rows={m.exclusions}
              columns={[{ key: "l", label: "Reason", render: (r) => r.label }, { key: "n", label: "Cases", align: "n", render: (r) => r.n }]} />
          </div>
        </Card>
        <Card data-reveal>
          <h2 className="text-lg">Crime labels against the cited law sections</h2>
          <p className="mt-1 text-sm text-muted-ink">{m.mismatches} cases had a label that disagreed with the cited sections. Types with no section mapping are not checked: {m.not_checked.join(", ") || "none"}.</p>
          <Scroll label="Cross-check by crime type" className="mt-3 max-h-80">
            <DataTable caption="Cross-check by crime type" rowKey={(r) => r.crime_type} rows={m.annotation}
              columns={[
                { key: "c", label: "Crime type", render: (r) => r.crime_type },
                { key: "n", label: "Cases", align: "n", render: (r) => r.n },
                { key: "k", label: "Checkable", align: "n", render: (r) => r.checkable },
                { key: "s", label: "Consistent", align: "n", render: (r) => r.share },
              ]} />
          </Scroll>
        </Card>
      </div>

      <div className="mb-6 grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card data-reveal>
          <h2 className="text-lg">Settings fixed in advance</h2>
          <div className="mt-3">
            <DataTable caption="Audit settings" rowKey={(r) => r.key} rows={m.config}
              columns={[{ key: "k", label: "Setting", render: (r) => <span className="num">{r.key}</span> }, { key: "v", label: "Value", align: "n", render: (r) => r.value }]} />
          </div>
        </Card>
        <Card data-reveal>
          <h2 className="text-lg">Later analyses, labelled post hoc</h2>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm">
            {m.posthoc.map((p) => <li key={p.file}>{p.title}, added {p.date}</li>)}
          </ul>
          <h3 className="mt-4 text-base">Earlier phases</h3>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm">
            {m.history.map((h) => <li key={h.phase}>{h.phase}, {h.date}: {h.source}</li>)}
          </ul>
        </Card>
      </div>

      <Card data-reveal>
        <h2 className="text-lg">Where the numbers come from</h2>
        <p className="mt-1 text-sm text-muted-ink">This page reads one data file built from saved, hash-checked results. If a saved file changed, the build refused to run.</p>
        <dl className="mt-3 grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-[12rem_1fr]">
          <dt className="font-medium">Build</dt><dd className="num">{manifest.build_id}</dd>
          <dt className="font-medium">Release</dt><dd className="num">{release.id} ({release.profile})</dd>
          <dt className="font-medium">Measurement generation</dt>
          <dd>{release.generation} (the corrected offence-section reader, and each order's cancellation status read from its heading). Results from the earlier reader are kept only where a page labels them as the earlier record.</dd>
          <dt className="font-medium">File check</dt>
          <dd data-integrity={verified ? "verified" : "not-verified"}>
            {verified
              ? "The data files matched the SHA-256 recorded for this release. Release folders are never rewritten; a new build gets a new folder."
              : "This browser context cannot compute hashes (plain http on a network address), so only the build-identity check was made."}
          </dd>
          <dt className="font-medium">Case table (SHA-256)</dt><dd className="num break-all">{m.data_hash}</dd>
          <dt className="font-medium">Data file (SHA-256)</dt><dd className="num break-all">{manifest.bundle_sha256}</dd>
        </dl>
      </Card>
    </>
  );
}
