import { Link } from "react-router-dom";
import { scaleLinear } from "d3-scale";
import { pp } from "../../lib/format";
import { AxisRow, ChartRow } from "../ui";

export interface DivergingItem {
  key: string;
  name: string;
  n: number;
  diff: number; // percentage points, observed minus expected
  status: string;
  statusLabel: string;
  href?: string;
}

const FLAGGED = new Set(["robust", "sensitive"]);

/** Observed minus expected grant rate per row. Left of zero: granted less often than comparable cases elsewhere. */
export function DivergingBars({ items, unit = "points" }: { items: DivergingItem[]; unit?: string }) {
  const max = Math.max(10, Math.ceil(Math.max(...items.map((i) => Math.abs(i.diff))) / 5) * 5);
  const x = scaleLinear().domain([-max, max]).range([0, 100]);
  const ticks = [-max, -max / 2, 0, max / 2, max];
  return (
    <div role="list" aria-label={`Gap in grant rate by row, in percentage ${unit}`} className="text-sm">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-2 text-xs text-muted-ink">
        <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-3 rounded-sm bg-stricter" aria-hidden />Granted less often than comparable cases elsewhere</span>
        <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-3 rounded-sm bg-lenient" aria-hidden />Granted more often</span>
      </div>
      {items.map((item) => {
        const flagged = FLAGGED.has(item.status);
        const left = item.diff < 0;
        const width = Math.abs(x(item.diff) - 50);
        const color = left ? "var(--color-stricter)" : "var(--color-lenient)";
        const track = (
          <>
            <span className="absolute inset-y-0 left-1/2 w-px bg-border-strong" />
            <span
              className={`absolute top-1 h-5 rounded-sm ${flagged ? "" : "hatch"}`}
              style={{
                left: left ? `${50 - width}%` : "50%",
                width: `${Math.max(width, 0.6)}%`,
                background: flagged ? color : undefined,
                outline: `2px ${item.status === "untestable" ? "dashed" : "solid"} ${color}`,
                outlineOffset: "-2px",
              }}
            />
          </>
        );
        const label = `${item.name}: ${pp(item.diff)}, ${item.statusLabel}, ${item.n} cases`;
        const row = (
          <ChartRow
            label={<span className="block truncate font-medium">{item.name}</span>}
            track={track}
            value={<span className="num whitespace-nowrap">{pp(item.diff)} <span className="hidden text-xs text-muted-ink md:inline">· {item.n.toLocaleString("en-US")}</span><span className="sr-only">, {item.statusLabel}, {item.n.toLocaleString("en-US")} cases</span></span>}
            valueW="sm:w-40"
            ariaLabel={item.href ? undefined : label}
            role={item.href ? undefined : "listitem"}
          />
        );
        return item.href ? (
          <div key={item.key} role="listitem">
            <Link to={item.href} className="block rounded-md text-ink no-underline hover:bg-muted hover:text-ink">
              {row}
            </Link>
          </div>
        ) : (
          <div key={item.key}>{row}</div>
        );
      })}
      <AxisRow valueW="sm:w-40" ticks={ticks.map((t) => (
        <span key={t} className="num absolute -translate-x-1/2" style={{ left: `${x(t)}%` }}>{t > 0 ? `+${t}` : t}</span>
      ))} />
      <p className="mt-3 flex flex-wrap gap-x-5 gap-y-1 px-2 text-xs text-muted-ink">
        <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-5 rounded-sm bg-lenient" aria-hidden />Solid: flagged by the main analysis</span>
        <span className="flex items-center gap-1.5"><i className="hatch inline-block h-3 w-5 rounded-sm border border-border-strong" aria-hidden />Hatched: no difference detected</span>
        <span className="hidden md:inline">Number after the gap: cases in the region</span>
      </p>
    </div>
  );
}
