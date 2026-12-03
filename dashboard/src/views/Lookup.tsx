import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useData } from "../data";
import { Card, ChartFrame, DataTable, PageHeader, Scroll } from "../components/ui";
import { Omitted } from "../components/Omitted";
import { IntervalBar } from "../components/charts/Bars";
import { BAND_LABEL, int, pct } from "../lib/format";
import { categories, courtsFor, coverage, resolve, sectionsFor, sentence, type Selection } from "../lib/lookup";

const BAND_NOTE: Record<string, string> = {
  not_recorded: "Not recorded means the judgment did not state how long the applicant had been in custody. It does not mean a short or a long stay.",
  under_6m: "Custody is counted in days up to the decision where the judgment recorded it. Under 6 months means fewer than 183 days.",
  "6_12m": "Custody is counted in days up to the decision where the judgment recorded it. 6 to 12 months means 183 to 365 days.",
  over_12m: "Custody is counted in days up to the decision where the judgment recorded it. Over 12 months means more than 365 days.",
};

const NOTES = [
  "Comparable means the same offense category plus whatever you narrow it by. Regular and anticipatory bail are not separated.",
  "Custody duration is recorded for about one in five cases, so most cases sit under Not recorded.",
  "Case IDs (bail1200_N) are row numbers in the public IndianBailJudgments-1200 file on Hugging Face, which is how to find a case in its source. They are not official law-report citations. A court is shown only where its group has enough cases.",
  "This is the share of past decided cases in this group that were granted. It is not the chance that any bail application will succeed, and it says nothing about any particular matter. It is not legal advice.",
  "The cases are a curated sample of 1,200 judgments, not a random sample of Indian bail decisions, and the groups do not account for details such as the quantity of a drug, the stage of the case or the accused's history.",
];

function Select({ label, value, onChange, children, hint }: { label: string; value: string; onChange: (v: string) => void; children: React.ReactNode; hint?: string }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}
              className="min-h-11 w-full rounded-lg border border-border-strong bg-card px-3 text-base">
        {children}
      </select>
      {hint && <span className="mt-1 block text-xs text-muted-ink">{hint}</span>}
    </label>
  );
}

export function LookupView() {
  const { bundle } = useData();
  if (!bundle.lookup)
    return <Omitted title="Precedent lookup" what="The precedent lookup lists decided cases one by one (a record id, the outcome and the year for each), so it is left out of the public snapshot." />;
  return <LookupBody />;
}

function LookupBody() {
  const { bundle } = useData();
  const lk = bundle.lookup!;
  const [params, setParams] = useSearchParams();
  const cats = useMemo(() => categories(lk), [lk]);
  const category = cats.includes(params.get("category") ?? "") ? params.get("category")! : cats[0];
  const courts = courtsFor(lk, category);
  const sections = sectionsFor(lk, category);
  const pick = (name: string, options: string[], fallback: string) => (options.includes(params.get(name) ?? "") ? params.get(name)! : fallback);
  const sel: Selection = {
    category,
    court: pick("court", courts.map((c) => c.court), lk.any),
    band: pick("band", lk.bands, lk.any),
    section: pick("section", sections.map((s) => s.section), lk.any),
  };
  const set = (patch: Partial<Selection>, keepCourt = false) => {
    const next = { ...sel, ...patch };
    const reset = "category" in patch;
    const q: Record<string, string> = { category: next.category };
    if (!reset || keepCourt) if (next.court !== lk.any) q.court = next.court;
    if (!reset) {
      if (next.band !== lk.any) q.band = next.band;
      if (next.section !== lk.any) q.section = next.section;
    }
    setParams(q, { replace: true });
  };
  const result = resolve(lk, sel);
  const cov = useMemo(() => coverage(lk), [lk]);
  const short = (court: string) =>
    court.replace(/ High Court,?\s*/, " ").replace(" Bench", "").replace("Supreme Court of India", "Supreme Court").trim();

  return (
    <>
      <PageHeader
        title="Precedent lookup"
        lead="Choose an offense category and, if you want, narrow by court, custody band and primary IPC section. The result is a summary of comparable decided cases. Nothing can be typed in, and nothing about any particular matter is asked or used."
      />

      <Card data-reveal className="mb-6">
        <form onSubmit={(e) => e.preventDefault()} aria-label="Lookup filters" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Select label="Offense category" value={category} onChange={(v) => set({ category: v })}>
            {cats.map((c) => <option key={c} value={c}>{c}</option>)}
          </Select>
          <Select label="Court" value={sel.court} onChange={(v) => set({ court: v })}
                  hint={courts.length ? "Courts with at least 5 comparable cases are listed." : "No court has enough cases on its own."}>
            <option value={lk.any}>All courts</option>
            {courts.map((c) => <option key={c.court} value={c.court}>{c.court} ({c.n})</option>)}
          </Select>
          <Select label="Custody band" value={sel.band} onChange={(v) => set({ band: v })}>
            <option value={lk.any}>Any custody band</option>
            {lk.bands.map((b) => <option key={b} value={b}>{BAND_LABEL[b]}</option>)}
          </Select>
          <Select label="Primary IPC section" value={sel.section} onChange={(v) => set({ section: v })}
                  hint={sections.length ? "Sections with at least 5 comparable cases." : "No section has enough cases."}>
            <option value={lk.any}>Any section</option>
            {sections.map((s) => <option key={s.section} value={s.section}>Section {s.section} ({s.n})</option>)}
          </Select>
        </form>
      </Card>

      <section aria-live="polite" aria-label="Lookup result" data-reveal className="mb-8">
        {result.status === "ok" ? (
          <Card>
            <h2 className="text-xl">{sentence(result.cell)}</h2>
            <p className="mt-1 text-sm text-muted-ink">
              Granted in <span className="num">{pct(result.cell.grants / result.cell.n, 1)}</span> of these cases. With this many cases, the true rate could plausibly be anywhere from <span className="num">{pct(result.cell.low)}</span> to <span className="num">{pct(result.cell.high)}</span> (95% interval).
            </p>
            <div className="mt-5 max-w-2xl"><IntervalBar rate={result.cell.grants / result.cell.n} low={result.cell.low} high={result.cell.high} /></div>
            <h3 className="mt-6 text-base">Decided cases behind this figure</h3>
            <Scroll label="Decided cases behind this figure" className="mt-2 max-h-[26rem]">
              <DataTable caption={`${int(result.cases.length)} decided cases`} rowKey={(r) => r.id} rows={result.cases}
                columns={[
                  { key: "id", label: "Case ID", render: (r) => <span className="num">{r.id}</span>, sort: (r) => r.id },
                  { key: "court", label: "Court", render: (r) => r.court ?? <span className="text-muted-ink">Not shown</span>, sort: (r) => r.court ?? "" },
                  { key: "year", label: "Year", align: "n", render: (r) => r.year ?? "unknown", sort: (r) => r.year ?? 0 },
                  { key: "out", label: "Outcome", render: (r) => (r.outcome === "granted" ? "Bail granted" : "Bail denied"), sort: (r) => r.outcome },
                ]} />
            </Scroll>
          </Card>
        ) : (
          <Card className="border-border-strong bg-muted/50">
            <h2 className="text-xl">Insufficient data</h2>
            <p className="mt-1 text-sm">
              Fewer than {lk.min_cell} comparable decided cases match these choices, so no figure is shown. Try All courts, Any custody band or Any section. This is a gap in the data, not a finding.
            </p>
          </Card>
        )}
        <ul className="mt-4 list-disc space-y-1 pl-5 text-sm text-muted-ink">
          {sel.band !== lk.any && <li>{BAND_NOTE[sel.band]}</li>}
          {NOTES.map((n) => <li key={n}>{n}</li>)}
          <li>To read decided orders for a similar group of larger-data cases, see <Link to="/orders" className="font-medium text-primary underline">Precedent orders</Link>. Those are different cases from the ones above and are filtered by court, offense type and bail type only.</li>
        </ul>
      </section>

      <ChartFrame
        title="Where there is enough data"
        summary={`Each filled square is an offense category and court with at least ${lk.min_cell} comparable decided cases; hatched squares have too few. Select a square to open it above.`}
        note={`Cases outside the lookup: ${int(lk.n_decided - lk.n_placed)} of ${int(lk.n_decided)} have no offense category or court recorded.`}
        table={
          <DataTable caption="Cases per offense category and court" rowKey={(r) => r.category} rows={cov.categories.map((c) => ({ category: c }))}
            columns={[
              { key: "c", label: "Offense category", render: (r) => r.category },
              ...cov.courts.map((court) => ({ key: court, label: short(court), align: "n" as const, render: (r: { category: string }) => cov.n.get(`${r.category}${lk.separator}${court}`) ?? "–" })),
            ]} />
        }
      >
        <div role="region" aria-label="Coverage map" tabIndex={0} className="relative overflow-x-auto">
          <table className="border-separate border-spacing-1 text-xs">
            <caption className="sr-only">Coverage by offense category and court</caption>
            <thead>
              <tr>
                <th scope="col" className="sticky left-0 bg-card pr-2 text-left font-semibold">Offense category</th>
                {cov.courts.map((court) => (
                  <th key={court} scope="col" className="w-16 min-w-16 px-1 align-bottom font-medium text-muted-ink"><span className="block [writing-mode:vertical-rl] rotate-180 whitespace-nowrap py-1" title={court}>{short(court)}</span></th>
                ))}
              </tr>
            </thead>
            <tbody>
              {cov.categories.map((category) => (
                <tr key={category}>
                  <th scope="row" className="sticky left-0 whitespace-nowrap bg-card pr-2 text-left font-medium">{category}</th>
                  {cov.courts.map((court) => {
                    const n = cov.n.get(`${category}${lk.separator}${court}`);
                    return (
                      <td key={court} className="p-0 text-center">
                        {n ? (
                          <button type="button" onClick={() => set({ category, court }, true)}
                                  aria-label={`${category}, ${court}: ${n} cases. Open this lookup.`}
                                  className="num h-8 w-full min-w-12 rounded bg-primary font-medium text-white hover:bg-primary-hover">{n}</button>
                        ) : (
                          <span className="hatch block h-8 min-w-12 rounded border border-border"><span className="sr-only">{category}, {court}: insufficient data</span></span>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </ChartFrame>
    </>
  );
}
