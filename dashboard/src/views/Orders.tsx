import { useSearchParams } from "react-router-dom";
import { ExternalLink, TriangleAlert } from "lucide-react";
import { useData, useOrders } from "../data";
import { Card, Chip, DataTable, PageHeader } from "../components/ui";
import { Omitted } from "../components/Omitted";
import { ANY, PAGE_SIZE, decided, matchOrders, orderUrl, type OrderQuery } from "../lib/orders";
import { int } from "../lib/format";
import type { OrderRow, OrdersDoc } from "../types";

function Select({ label, value, onChange, children }: { label: string; value: string; onChange: (v: string) => void; children: React.ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} className="min-h-11 w-full rounded-lg border border-border-strong bg-card px-3 text-base">
        {children}
      </select>
    </label>
  );
}

const cap = (s: string) => s[0].toUpperCase() + s.slice(1);

function Results({ doc, query, page, setPage }: { doc: OrdersDoc; query: OrderQuery; page: number; setPage: (p: number) => void }) {
  const match = matchOrders(doc, query);
  const where = [query.court === ANY ? "any court" : query.court, query.category === ANY ? "any offense type" : query.category, query.bail === ANY ? "any bail type" : `${query.bail} bail`];
  if (!match.enough)
    return (
      <Card data-reveal role="region" aria-label="Orders result">
        <h2 className="text-lg">Insufficient data</h2>
        <p className="mt-1 text-sm text-muted-ink">
          Fewer than {doc.min_cell} comparable decided orders match {where.join(", ")}, so none are listed. Choose a wider group.
        </p>
      </Card>
    );
  const pages = Math.max(1, Math.ceil(match.rows.length / PAGE_SIZE));
  const at = Math.min(page, pages - 1);
  const shown = match.rows.slice(at * PAGE_SIZE, (at + 1) * PAGE_SIZE);
  return (
    <Card data-reveal role="region" aria-label="Orders result">
      <h2 className="text-lg">
        {int(match.groupN)} comparable decided orders; {int(match.granted)} recorded as granted.
      </h2>
      <p className="mt-1 text-sm text-muted-ink">
        Showing {match.rows.length ? `${at * PAGE_SIZE + 1} to ${at * PAGE_SIZE + shown.length} of ${int(match.rows.length)}` : "none"} for {where.join(", ")}
        {query.outcome === ANY ? "" : `, recorded outcome ${query.outcome}`}, newest first. Outcomes are as recorded by the court; no person has checked them.
      </p>
      <div className="mt-3">
        <DataTable<OrderRow>
          caption="Comparable decided orders"
          rowKey={(r) => r[7] || `${r[0]}-${r[1]}-${r[4]}-${r[5]}-${r[6]}-${r[3]}-${shown.indexOf(r)}`}
          rows={shown}
          columns={[
            { key: "d", label: "Decided", render: (r) => decided(r) },
            { key: "c", label: "Court", render: (r) => doc.dicts.courts[r[0]] },
            { key: "o", label: "Offense type", render: (r) => doc.dicts.categories[r[1]] },
            { key: "b", label: "Bail type", render: (r) => doc.dicts.bail_types[r[2]] },
            { key: "s", label: "IPC sections", render: (r) => (r[6] ? r[6].split(";").join(", ") : "none stated") },
            { key: "r", label: "Recorded outcome", render: (r) => <Chip tone={r[3] === 0 ? "passed" : "none"}>{cap(doc.dicts.outcomes[r[3]])}</Chip> },
            {
              key: "l", label: "Order",
              render: (r) => r[7] === "" ? (
                <span className="text-muted-ink">Link withheld</span>
              ) : (
                <a data-order-link href={orderUrl(doc, r)} target="_blank" rel="noopener noreferrer"
                   aria-label={`Open order, decided ${decided(r)}, ${doc.dicts.courts[r[0]]} (public PDF, opens in a new tab)`}
                   className="inline-flex items-center gap-1 whitespace-nowrap">
                  Open order <ExternalLink size={14} aria-hidden />
                </a>
              ),
            },
          ]}
        />
      </div>
      {pages > 1 && (
        <div className="mt-3 flex items-center gap-3 text-sm">
          <button type="button" disabled={at === 0} onClick={() => setPage(at - 1)} className="min-h-10 rounded-md border border-border-strong px-3 font-medium text-primary hover:bg-muted disabled:opacity-50">Previous 20</button>
          <span className="num">Page {at + 1} of {pages}</span>
          <button type="button" disabled={at >= pages - 1} onClick={() => setPage(at + 1)} className="min-h-10 rounded-md border border-border-strong px-3 font-medium text-primary hover:bg-muted disabled:opacity-50">Next 20</button>
        </div>
      )}
    </Card>
  );
}

export function OrdersView() {
  const { bundle } = useData();
  const summary = bundle.orders;
  const { doc, error } = useOrders();
  const [params, setParams] = useSearchParams();
  const query: OrderQuery = {
    court: params.get("court") ?? ANY, category: params.get("category") ?? ANY,
    bail: params.get("bail") ?? ANY, outcome: params.get("outcome") ?? ANY,
  };
  const page = Math.max(0, Number(params.get("page") ?? 0) || 0);
  const set = (patch: Partial<OrderQuery>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(patch)) (v === ANY ? next.delete(k) : next.set(k, v));
    next.delete("page");
    setParams(next, { replace: true });
  };
  const setPage = (p: number) => {
    const next = new URLSearchParams(params);
    if (p === 0) next.delete("page"); else next.set("page", String(p));
    setParams(next, { replace: true });
  };

  if (!summary)
    return <Omitted title="Precedent orders" what="This build does not include the precedent-orders file. In the public snapshot that file is left out because it lists decided orders one by one, with a link to each document." />;
  return (
    <>
      <PageHeader
        title="Precedent orders"
        lead={<>Find comparable decided High Court bail orders, with a link to each public order. Choose from fixed lists; nothing is typed in. {int(summary.n)} orders from {summary.dicts.courts.length} courts are covered.</>}
      />

      <Card data-reveal className="mb-6 flex gap-3 border-accent bg-accent-soft/40" aria-label="What this page does and does not show">
        <TriangleAlert className="mt-0.5 shrink-0 text-accent" size={20} aria-hidden />
        <div className="space-y-1.5 text-sm">
          <p><strong>Read this first.</strong> This is a research aid for finding decided orders. It does not say what will happen in any matter, and it is not legal advice.</p>
          <p>Outcomes come from a court-typed field. No person has checked them; model readers confirmed a sample in some courts only (see the larger data set page). Where a court files regular and anticipatory bail under one case type, only orders that name their bail type are listed. The orders are public documents from the open AWS High Court Judgments release (Dattam Labs, CC-BY-4.0). The link address of each order contains the court&apos;s case number, which this page does not display. Links to sexual-offence orders (which include POCSO orders) are withheld because such orders can identify a complainant; they are counted but not linked. Orders are not filtered by custody time or by the details of the offense, so two orders in the same group can differ in ways this page does not show.</p>
        </div>
      </Card>

      <Card data-reveal className="mb-6">
        <h2 className="mb-3 text-lg">Choose a group of orders</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Select label="Court" value={query.court} onChange={(v) => set({ court: v })}>
            <option value={ANY}>Any court</option>
            {summary.dicts.courts.map((c) => <option key={c} value={c}>{c}</option>)}
          </Select>
          <Select label="Offense type" value={query.category} onChange={(v) => set({ category: v })}>
            <option value={ANY}>Any offense type</option>
            {summary.dicts.categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </Select>
          <Select label="Bail type" value={query.bail} onChange={(v) => set({ bail: v })}>
            <option value={ANY}>Any bail type</option>
            {summary.dicts.bail_types.map((c) => <option key={c} value={c}>{c}</option>)}
          </Select>
          <Select label="Recorded outcome" value={query.outcome} onChange={(v) => set({ outcome: v })}>
            <option value={ANY}>Any outcome</option>
            {summary.dicts.outcomes.map((c) => <option key={c} value={c}>{cap(c)}</option>)}
          </Select>
        </div>
      </Card>

      {error && <p role="alert" className="rounded-lg border border-bad bg-bad-soft p-4">The orders file could not be loaded. ({error})</p>}
      {!doc && !error && <p role="status" className="text-muted-ink">Loading the orders…</p>}
      {doc && <Results doc={doc} query={query} page={page} setPage={setPage} />}
    </>
  );
}
