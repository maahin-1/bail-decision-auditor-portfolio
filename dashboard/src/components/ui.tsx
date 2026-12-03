import { useId, useMemo, useState, type HTMLAttributes, type ReactNode } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, CheckCircle2, CircleDashed, CircleHelp, Flag, Info, XCircle } from "lucide-react";

export type Tone = "headline" | "signal" | "none" | "unchecked" | "passed" | "failed" | "info" | "pending";

const TONES: Record<Tone, { cls: string; icon: ReactNode }> = {
  headline: { cls: "bg-accent-soft text-accent-ink border-accent", icon: <Flag size={14} aria-hidden /> },
  signal: { cls: "bg-accent-soft text-accent-ink border-accent border-dashed", icon: <Flag size={14} aria-hidden /> },
  none: { cls: "bg-muted text-muted-ink border-border-strong", icon: <CircleDashed size={14} aria-hidden /> },
  unchecked: { cls: "bg-muted text-muted-ink border-border-strong border-dashed", icon: <CircleHelp size={14} aria-hidden /> },
  passed: { cls: "bg-ok-soft text-ok border-ok", icon: <CheckCircle2 size={14} aria-hidden /> },
  failed: { cls: "bg-bad-soft text-bad border-bad", icon: <XCircle size={14} aria-hidden /> },
  info: { cls: "bg-info-soft text-primary border-primary", icon: <Info size={14} aria-hidden /> },
  pending: { cls: "bg-muted text-muted-ink border-border-strong border-dashed", icon: <CircleHelp size={14} aria-hidden /> },
};

/** A status chip. `wrap` lets a long label break onto lines instead of forcing the page wider on a phone. */
export function Chip({ tone, children, wrap = false }: { tone: Tone; children: ReactNode; wrap?: boolean }) {
  const t = TONES[tone];
  return (
    <span className={`status-chip inline-flex max-w-full items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs font-medium ${wrap ? "" : "whitespace-nowrap"} ${t.cls}`}>
      {t.icon}
      {children}
    </span>
  );
}

export function regionTone(status: string): Tone {
  if (status === "robust") return "headline";
  if (status === "sensitive") return "signal";
  if (status === "untestable") return "unchecked";
  return "none";
}

export function verdictTone(verdict: string): Tone {
  return verdict === "passed" ? "passed" : verdict === "failed" ? "failed" : verdict === "info" ? "info" : "pending";
}

export function Card({ children, className = "", ...rest }: { children: ReactNode; className?: string } & HTMLAttributes<HTMLElement>) {
  return (
    // The default border and surface colours apply only when the caller does not pass its own: both are Tailwind utilities, and the
    // generated order, not the class order, decides which wins, so passing border-accent next to border-border silently lost.
    <section className={`research-panel rounded-xl border p-5 ${/(^|\s)border-/.test(className) ? "" : "border-border"} ${/(^|\s)bg-/.test(className) ? "" : "bg-card"} ${className}`} {...rest}>
      {children}
    </section>
  );
}

export function PageHeader({ title, lead, children }: { title: string; lead?: ReactNode; children?: ReactNode }) {
  return (
    <header data-reveal className="page-heading mb-6 max-w-3xl">
      <h1 className="text-2xl sm:text-3xl">{title}</h1>
      {lead && <p className="mt-2 text-base text-muted-ink">{lead}</p>}
      {children}
    </header>
  );
}

export function Stat({ label, value, note, tone }: { label: string; value: ReactNode; note?: ReactNode; tone?: Tone }) {
  return (
    <div data-reveal className="research-stat p-4">
      <p className="text-xs font-medium text-muted-ink">{label}</p>
      <p className="num mt-1 text-2xl font-semibold text-heading">{value}</p>
      {tone && note && (
        <div className="mt-2">
          <Chip tone={tone}>{note}</Chip>
        </div>
      )}
      {!tone && note && <p className="mt-1 text-sm text-muted-ink">{note}</p>}
    </div>
  );
}

export interface Column<T> {
  key: string;
  label: string;
  align?: "n";
  render: (row: T) => ReactNode;
  sort?: (row: T) => number | string;
}

export function DataTable<T>({ caption, columns, rows, initialSort, rowKey }: {
  caption: string;
  columns: Column<T>[];
  rows: T[];
  initialSort?: { key: string; dir: "asc" | "desc" };
  rowKey: (row: T) => string;
}) {
  const [sort, setSort] = useState(initialSort ?? null);
  const sorted = useMemo(() => {
    const col = columns.find((c) => c.key === sort?.key);
    if (!col?.sort || !sort) return rows;
    const get = col.sort;
    const dir = sort.dir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const x = get(a);
      const y = get(b);
      return (x < y ? -1 : x > y ? 1 : 0) * dir;
    });
  }, [rows, columns, sort]);
  return (
    <div role="region" aria-label={caption} tabIndex={0} className="relative overflow-x-auto">
      <table className="data">
        <caption>{caption}</caption>
        <thead>
          <tr>
            {columns.map((c) => {
              const active = sort?.key === c.key;
              return (
                <th
                  key={c.key}
                  scope="col"
                  className={c.align === "n" ? "n" : ""}
                  aria-sort={active ? (sort!.dir === "asc" ? "ascending" : "descending") : c.sort ? "none" : undefined}
                >
                  {c.sort ? (
                    <button
                      type="button"
                      className="inline-flex min-h-8 items-center gap-1 font-semibold"
                      onClick={() => setSort({ key: c.key, dir: active && sort!.dir === "asc" ? "desc" : "asc" })}
                    >
                      {c.label}
                      {active ? (
                        sort!.dir === "asc" ? <ArrowUp size={13} aria-hidden /> : <ArrowDown size={13} aria-hidden />
                      ) : (
                        <ArrowUpDown size={13} aria-hidden className="opacity-50" />
                      )}
                    </button>
                  ) : (
                    c.label
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row) => (
            <tr key={rowKey(row)}>
              {columns.map((c) => (
                <td key={c.key} className={c.align === "n" ? "n num" : ""}>
                  {c.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A chart with a one-sentence text summary and the data behind it, reachable by keyboard. */
export function ChartFrame({ title, summary, table, children, note }: {
  title: string;
  summary: ReactNode;
  table: ReactNode;
  children: ReactNode;
  note?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <figure data-reveal className="research-chart m-0 rounded-xl border border-border bg-card p-5">
      <figcaption>
        <h2 className="text-lg">{title}</h2>
        <p className="mt-1 text-sm text-muted-ink">{summary}</p>
      </figcaption>
      <div className="mt-4">{children}</div>
      {note && <p className="mt-3 text-xs text-muted-ink">{note}</p>}
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        className="mt-3 min-h-10 rounded-md border border-border-strong px-3 text-sm font-medium text-primary hover:bg-muted"
      >
        {open ? "Hide data" : "Show data"}
      </button>
      <div id={id} hidden={!open} className="mt-3">
        {open && table}
      </div>
    </figure>
  );
}


/** One chart row: label and value share a line on narrow screens, with the track below; on wide screens all three
 *  sit on one line. `labelW` and `valueW` are Tailwind width classes used from the sm breakpoint up. */
export function ChartRow({ label, track, value, labelW = "sm:w-44", valueW = "sm:w-28", tall = "h-7", role, ariaLabel }: {
  label: ReactNode;
  track: ReactNode;
  value?: ReactNode;
  labelW?: string;
  valueW?: string;
  tall?: string;
  role?: string;
  ariaLabel?: string;
}) {
  return (
    <div role={role} aria-label={ariaLabel} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-0.5 px-2 py-1.5 sm:flex sm:min-h-11 sm:py-0">
      <span className={`col-start-1 row-start-1 min-w-0 sm:shrink-0 ${labelW}`}>{label}</span>
      <span className={`relative col-span-2 row-start-2 block ${tall} sm:flex-1`} aria-hidden>{track}</span>
      <span className={`col-start-2 row-start-1 text-right sm:shrink-0 ${valueW}`}>{value}</span>
    </div>
  );
}

/** Axis labels under a ChartRow list, aligned with the tracks. */
export function AxisRow({ ticks, labelW = "sm:w-44", valueW = "sm:w-28" }: {
  ticks: ReactNode;
  labelW?: string;
  valueW?: string;
}) {
  return (
    <div className="mt-1 flex gap-3 px-2 text-xs text-muted-ink" aria-hidden>
      <span className={`hidden shrink-0 sm:block ${labelW}`} />
      <span className="relative mx-2 h-5 flex-1 sm:mx-0">{ticks}</span>
      <span className={`hidden shrink-0 sm:block ${valueW}`} />
    </div>
  );
}


/** A scrollable region that keyboard users can reach and scroll. */
export function Scroll({ label, className = "", children }: { label: string; className?: string; children: ReactNode }) {
  return (
    <div role="region" aria-label={`${label}, scrolling area`} tabIndex={0} className={`relative overflow-auto ${className}`}>
      {children}
    </div>
  );
}
