import { scaleLinear } from "d3-scale";
import type { GroupPoint } from "../../types";
import { int, pct } from "../../lib/format";
import { AxisRow, ChartRow } from "../ui";

const x = scaleLinear().domain([0, 1]).range([0, 100]);
const GRID = [0, 0.25, 0.5, 0.75, 1];

/** Grant rate per offense type, Regular bail (circle) and Anticipatory bail (diamond), with 95% intervals. */
export function DotRange({ points }: { points: GroupPoint[] }) {
  const types = [...new Set(points.map((p) => p.crime_type))].sort();
  const byKey = new Map(points.map((p) => [`${p.crime_type}|${p.bail_type}`, p]));
  return (
    <div role="list" aria-label="Grant rate by offense type and bail type" className="text-sm">
      <p className="mb-2 flex flex-wrap gap-x-5 gap-y-1 px-2 text-xs text-muted-ink">
        <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-3 rounded-full bg-primary" aria-hidden />Regular bail</span>
        <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-3 rotate-45 bg-stricter" aria-hidden />Anticipatory bail</span>
        <span>Bars show the 95% interval. A group with fewer than 5 cases is not drawn.</span>
      </p>
      {types.map((type) => {
        const marks = ["Regular", "Anticipatory"].map((bail) => byKey.get(`${type}|${bail}`)).filter(Boolean) as GroupPoint[];
        const label = `${type}: ` + marks.map((m) => m.grant_rate == null ? `${m.bail_type} bail, too few cases` :
          `${m.bail_type} bail ${pct(m.grant_rate)} of ${m.n} (interval ${pct(m.low)} to ${pct(m.high)})`).join("; ");
        return (
          <div key={type} role="listitem" aria-label={label}>
            <ChartRow
              tall="h-10"
              valueW="sm:w-44"
              label={<span className="block font-medium">{type}</span>}
              value={
                <span className="num block text-xs text-muted-ink">
                  {marks.map((m) => (
                    <span key={m.bail_type} className="mr-2 whitespace-nowrap sm:mr-0 sm:block">
                      {m.bail_type[0]}: {m.grant_rate == null ? "few cases" : pct(m.grant_rate)} ({int(m.n)})
                    </span>
                  ))}
                </span>
              }
              track={
                <>
                  {GRID.map((t) => <span key={t} className="absolute inset-y-0 w-px bg-border" style={{ left: `${x(t)}%` }} />)}
                  {marks.map((m, i) => {
                    if (m.grant_rate == null || m.low == null || m.high == null) return null;
                    const top = i === 0 ? "30%" : "70%";
                    const color = m.bail_type === "Regular" ? "var(--color-primary)" : "var(--color-stricter)";
                    return (
                      <span key={m.bail_type}>
                        <span className="absolute h-0.5 -translate-y-1/2" style={{ top, left: `${x(m.low)}%`, width: `${x(m.high) - x(m.low)}%`, background: color, opacity: 0.55 }} />
                        <span className={`absolute h-3 w-3 -translate-x-1/2 -translate-y-1/2 ${m.bail_type === "Regular" ? "rounded-full" : "rotate-45"}`}
                              style={{ top, left: `${x(m.grant_rate)}%`, background: color }} />
                      </span>
                    );
                  })}
                </>
              }
            />
          </div>
        );
      })}
      <AxisRow valueW="sm:w-44" ticks={GRID.map((t) => (
        <span key={t} className="num absolute -translate-x-1/2" style={{ left: `${x(t)}%` }}>{pct(t)}</span>
      ))} />
    </div>
  );
}
