import { Link, useSearchParams } from "react-router-dom";
import { Calculator, Landmark, Search, TriangleAlert } from "lucide-react";
import { useData } from "../data";
import { Card, PageHeader, Scroll } from "../components/ui";
import { Waffle } from "../components/Waffle";
import { PLAIN } from "../lib/similarCopy";
import {
  bailLabel, bailName, bailNote, categoryNote, categoryOption, categoryPlain, cellFor, ordersLink, outOf100, peers, range100, resolvePick, rowNotes, wobbles,
  type Pick, type Wobble,
} from "../lib/similar";
import { int, pct } from "../lib/format";
import type { Similar, SimilarCell } from "../types";

const STEP_ICONS = [Landmark, Calculator, Search];

function Select({ id, label, value, onChange, children, hint }: { id: string; label: string; value: string; onChange: (v: string) => void; children: React.ReactNode; hint?: string }) {
  return (
    <div className="text-base">
      <label htmlFor={id} className="mb-1 block font-semibold">{label}</label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)} aria-describedby={hint ? `${id}-hint` : undefined}
              className="min-h-12 w-full rounded-lg border border-slate-500 bg-card px-3 text-base">
        {children}
      </select>
      {hint && <p id={`${id}-hint`} className="mt-1 text-base text-muted-ink">{hint}</p>}
    </div>
  );
}

function wobbleText(w: Wobble): string {
  switch (w.kind) {
    case "clear": return PLAIN.clear(w.court, w.share);
    case "kerala": return `${PLAIN.kerala} ${PLAIN.strict(w.rate, int(w.n))}`;
    case "keralaSmall": return `${PLAIN.kerala} ${PLAIN.strictSmall}`;
    case "jharkhand": return `${PLAIN.jharkhand(w.sample)} ${PLAIN.recorded(w.rate)}`;
    case "jharkhandSmall": return `${PLAIN.jharkhand(w.sample)} ${PLAIN.recordedSmall}`;
    case "gap": return `${PLAIN.gapNote} ${PLAIN.gap(w.low, w.high)}`;
    case "computers": return PLAIN.computers;
  }
}

function Answer({ pick, cell }: { pick: Pick; cell: SimilarCell | null }) {
  if (!cell)
    return (
      <Card data-reveal>
        <h2 className="text-xl">No number shown</h2>
        <p className="mt-2 text-lg">{PLAIN.noNumber}</p>
        <p className="mt-2 text-base text-muted-ink">{PLAIN.tryOther}</p>
      </Card>
    );
  const r = outOf100(cell);
  const [lo, hi] = range100(cell);
  return (
    <Card data-reveal>
      <h2 className="sr-only">The answer</h2>
      <div className="grid items-center gap-6 sm:grid-cols-[auto_1fr]">
        <div className="space-y-2 sm:order-2">
          <p className="text-base">{pick.court}, {categoryPlain(pick.category)}, {bailName(pick.bail)}.</p>
          <p className="text-2xl font-semibold leading-snug text-heading sm:text-3xl">{PLAIN.answer(r)}</p>
          <p className="text-lg">{PLAIN.yesMeans}</p>
          <p className="text-lg">{PLAIN.counted(int(cell.n))}</p>
          <p className="text-lg">{PLAIN.range(lo, hi)}</p>
          <p className="rounded-lg bg-accent-soft/60 p-3 text-base font-medium">{PLAIN.aboutOld}</p>
        </div>
        <div className="mx-auto w-full max-w-[260px] sm:order-1 sm:mx-0">
          <Waffle filled={r} />
          <p aria-hidden className="mt-2 flex flex-wrap gap-x-4 text-sm text-muted-ink">
            <span>{PLAIN.legendYes}</span>
            <span>{PLAIN.legendNo}</span>
          </p>
        </div>
      </div>
      <p data-adult className="mt-4 border-t border-border pt-3 text-base text-muted-ink">
        For lawyers: {int(cell.n)} orders, {int(cell.grants)} granted, 95% interval {pct(cell.low, 1)} to {pct(cell.high, 1)}.
      </p>
    </Card>
  );
}

function CannotCard() {
  return (
    <Card data-reveal className="border-border-strong">
      <h2 className="text-xl">{PLAIN.cannotTitle}</h2>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-lg">
        {PLAIN.cannot.map((line) => <li key={line}>{line}</li>)}
      </ul>
      <p className="mt-3 text-lg font-medium">{PLAIN.help}</p>
    </Card>
  );
}

function Others({ s, pick }: { s: Similar; pick: Pick }) {
  const rows = peers(s, pick);
  return (
    <Card data-reveal>
      <h2 className="text-xl">{PLAIN.othersTitle}</h2>
      <p className="mt-1 text-base text-muted-ink">{PLAIN.othersLead}</p>
      <ul role="list" className="mt-4 space-y-3 p-0">
        {rows.map(({ court, cell }) => {
          const r = cell ? outOf100(cell) : null;
          const notes = rowNotes(cell).map((n) => (n === "kerala" ? PLAIN.keralaTag : PLAIN.jharkhandTag));
          return (
            <li key={court} className="list-none">
              <p className={`text-base ${court === pick.court ? "font-semibold" : ""}`}>
                {r === null ? PLAIN.otherNone(court) : PLAIN.other(court, r, int(cell!.n))}
                {court === pick.court && <span className="ml-2 text-sm text-muted-ink">(picked)</span>}
                {notes.length > 0 && <span className="block text-sm font-normal text-muted-ink">Note: {notes.join("; ")}.</span>}
              </p>
              {r !== null && (
                <span aria-hidden className="mt-1 block h-3 w-full overflow-hidden rounded-full border border-border-strong bg-card">
                  <span className="block h-full bg-ok" style={{ width: `${r}%` }} />
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

function Careful({ s, pick, cell }: { s: Similar; pick: Pick; cell: SimilarCell }) {
  return (
    <Card data-reveal className="border-accent bg-accent-soft/40">
      <div className="flex gap-3">
        <TriangleAlert className="mt-1 shrink-0 text-accent" size={24} aria-hidden />
        <div>
          <h2 className="text-xl">{PLAIN.carefulTitle}</h2>
          <p className="mt-1 text-base text-muted-ink">{PLAIN.carefulLead}</p>
          <ul className="mt-3 list-disc space-y-2 pl-5 text-base">
            {wobbles(s, pick, cell).map((w) => <li key={w.kind}>{wobbleText(w)}</li>)}
          </ul>
        </div>
      </div>
    </Card>
  );
}

const SMALL = "too few to show";

function Details({ s, pick, cell }: { s: Similar; pick: Pick; cell: SimilarCell | null }) {
  const rows = peers(s, pick);
  return (
    <details data-reveal className="rounded-xl border border-border bg-card p-5 shadow-card">
      <summary className="min-h-11 text-lg font-semibold text-heading">For lawyers and researchers: the exact figures</summary>
      <div className="mt-4 space-y-4 text-sm">
        <p>
          <strong>Status.</strong> {s.status} {s.label}
        </p>
        <p data-scope>
          <strong>What the 30-order minimum is.</strong> {s.scope}
        </p>
        <Scroll label="Exact figures by court">
        <table className="data">
          <caption>Granted share of decided orders in the chosen group, by court (Wilson 95% intervals).</caption>
          <thead>
            <tr><th scope="col">Court</th><th scope="col" className="n">Orders</th><th scope="col" className="n">Granted</th><th scope="col" className="n">Share</th><th scope="col" className="n">95% interval</th><th scope="col" className="n">Strict bail-type rule</th><th scope="col" className="n">Recorded outcomes only</th></tr>
          </thead>
          <tbody>
            {rows.map(({ court, cell: c }) => (
              <tr key={court}>
                <th scope="row" className="font-normal">{court}{court === pick.court ? " (selected)" : ""}</th>
                {c ? (
                  <>
                    <td className="n num">{int(c.n)}</td><td className="n num">{int(c.grants)}</td><td className="n num">{pct(c.grants / c.n, 1)}</td>
                    <td className="n num">{pct(c.low, 1)} to {pct(c.high, 1)}</td>
                    <td className="n num">{c.strict ? `${pct(c.strict.grants / c.strict.n, 1)} (n ${int(c.strict.n)})` : c.strict_small ? SMALL : "same as main"}</td>
                    <td className="n num">{c.recorded_only ? `${pct(c.recorded_only.grants / c.recorded_only.n, 1)} (n ${int(c.recorded_only.n)})` : c.recorded_small ? SMALL : "no rule labels"}</td>
                  </>
                ) : (
                  <td colSpan={6}>No figure is shown for this group (too small, or next to a small group the display rule withholds).</td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
        </Scroll>
        <p>The strict column is the share under the strict bail-type rule, and reads &quot;same as main&quot; where it equals the main figure. The recorded-only column leaves out labels from the Jharkhand disposal-wording rule.</p>
        {cell && cell.rule_n != null && <p>{int(cell.rule_n)} of the {int(cell.n)} orders in the selected group carry a label from the Jharkhand disposal-wording rule ({s.rule_sample.granted} of {s.rule_sample.n} orders read in a fresh sample were granted), not from an individually read order.</p>}
        <p>
          Decided orders from {s.years[0]} to {s.years[1]}. The groups use the offence group (most serious section named) and the bail type of the published four-court comparison.
          They do not account for custody time, the quantity of a drug, the stage of the case or the accused&apos;s history. Orders with no recorded outcome (withdrawn, closed and similar) are not represented,
          so each share describes the orders that ended in a clear grant or denial.
        </p>
        <ul className="list-disc space-y-1 pl-5">
          {s.caveats.map((c) => <li key={c}>{c}</li>)}
        </ul>
        <ul role="list" className="space-y-1 p-0">
          <li className="list-none"><Link to="/larger" className="inline-flex min-h-11 items-center underline">The larger data set page: the court gap and how much it depends on the adjustment</Link></li>
          <li className="list-none"><Link to="/method" className="inline-flex min-h-11 items-center underline">Method and limits</Link></li>
        </ul>
      </div>
    </details>
  );
}

export function SimilarView() {
  const { bundle } = useData();
  const s = bundle.similar;
  const [params, setParams] = useSearchParams();
  if (!s) return <PageHeader title="Cases like this" lead="This build does not include the cases-like-this section." />;
  const pick = resolvePick(s, (name) => params.get(name));
  const cell = cellFor(s, pick);
  const set = (patch: Partial<Pick>) => {
    const next = { ...pick, ...patch };
    const q = new URLSearchParams({ court: next.court, category: next.category });
    if (next.bail !== s.either) q.set("bail", next.bail);
    setParams(q, { replace: true });
  };
  return (
    <>
      <PageHeader title="Cases like this" lead={PLAIN.oneLine} />

      <Card data-reveal className="mb-6">
        <h2 className="mb-3 text-xl">{PLAIN.stepsTitle}</h2>
        <ol role="list" className="m-0 grid list-none gap-4 p-0 sm:grid-cols-3">
          {PLAIN.steps.map((step, i) => {
            const Icon = STEP_ICONS[i];
            return (
              <li key={step.head} className="rounded-lg bg-muted/60 p-4">
                <p className="flex items-center gap-2 text-lg font-semibold text-heading">
                  <Icon size={22} aria-hidden /> <span>{step.head}</span>
                </p>
                <p className="mt-1 text-base">{step.body}</p>
              </li>
            );
          })}
        </ol>
        <p className="mt-4 text-base">{PLAIN.scope} {PLAIN.years(s.years[0], s.years[1])}</p>
      </Card>

      <Card data-reveal className="mb-6">
        <h2 className="mb-3 text-xl">{PLAIN.pickerTitle}</h2>
        <div className="grid max-w-2xl grid-cols-1 gap-4">
          <Select id="pick-court" label={PLAIN.court} value={pick.court} onChange={(v) => set({ court: v })} hint={PLAIN.courtHint}>
            {s.courts.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
          </Select>
          <Select id="pick-category" label={PLAIN.category} value={pick.category} onChange={(v) => set({ category: v })} hint={categoryNote(pick.category) || undefined}>
            {s.categories.map((c) => <option key={c} value={c}>{categoryOption(c)}</option>)}
          </Select>
          <Select id="pick-bail" label={PLAIN.bail} value={pick.bail} onChange={(v) => set({ bail: v })} hint={`${bailNote(pick.bail)} ${PLAIN.bailHint}`}>
            {[s.either, ...s.bail_types].map((b) => <option key={b} value={b}>{bailLabel(b)}</option>)}
          </Select>
        </div>
      </Card>

      <p role="status" className="sr-only">
        {cell
          ? `${pick.court}, ${pick.category}, ${bailName(pick.bail)}. ${PLAIN.answer(outOf100(cell))} ${PLAIN.counted(int(cell.n))}`
          : `${pick.court}, ${pick.category}, ${bailName(pick.bail)}. ${PLAIN.noNumber}`}
      </p>
      <div className="space-y-6">
        <Answer pick={pick} cell={cell} />
        <CannotCard />
        <Others s={s} pick={pick} />
        {cell && <Careful s={s} pick={pick} cell={cell} />}

        <Card data-reveal>
          <h2 className="text-xl">{PLAIN.readTitle}</h2>
          <p className="mt-1 text-base">{PLAIN.readLead}</p>
          {bundle.orders ? (
            <>
              <p className="mt-3">
                <Link to={ordersLink(pick)} className="inline-flex min-h-11 items-center rounded-lg bg-primary px-4 font-medium text-white no-underline hover:bg-primary-hover hover:text-white">
                  See the list of orders
                </Link>
              </p>
              <p className="mt-2 text-sm text-muted-ink">{PLAIN.readNote}</p>
            </>
          ) : (
            <p className="mt-3 text-sm text-muted-ink">The list of individual orders is not part of this build. The shares above are aggregate counts only.</p>
          )}
        </Card>

        <Details s={s} pick={pick} cell={cell} />
      </div>
    </>
  );
}
