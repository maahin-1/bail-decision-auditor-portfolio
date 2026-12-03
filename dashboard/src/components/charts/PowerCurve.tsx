import { useRef } from "react";
import { scaleLinear } from "d3-scale";
import type { PowerCurve as Power } from "../../types";
import { pct } from "../../lib/format";
import { useWidth } from "../../lib/useWidth";

/** Chance that a planted gap of a given size is flagged (main analysis) and confirmed as a headline finding. */
export function PowerCurve({ power }: { power: Power }) {
  const ref = useRef<HTMLDivElement>(null);
  const width = useWidth(ref, 560);
  const h = 260, m = { t: 16, r: 90, b: 44, l: 48 };
  const xs = power.curve.map((c) => c.points);
  const x = scaleLinear().domain([Math.min(...xs) - 2, Math.max(...xs) + 2]).range([m.l, width - m.r]);
  const y = scaleLinear().domain([0, 1]).range([h - m.b, m.t]);
  const line = (key: "main" | "robust") => power.curve.map((c, i) => `${i ? "L" : "M"}${x(c.points)},${y(c[key])}`).join(" ");
  return (
    <div ref={ref} className="w-full">
      <svg width={width} height={h} role="img" aria-label="Chance of detecting a planted gap, by gap size">
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line x1={m.l} x2={width - m.r} y1={y(t)} y2={y(t)} stroke="var(--color-border)" />
            <text x={m.l - 8} y={y(t)} textAnchor="end" dominantBaseline="middle" className="num" fontSize="11" fill="var(--color-muted-ink)">{pct(t)}</text>
          </g>
        ))}
        {power.curve.map((c) => (
          <text key={c.points} x={x(c.points)} y={h - m.b + 20} textAnchor="middle" className="num" fontSize="11" fill="var(--color-muted-ink)">{c.points}</text>
        ))}
        <text x={(m.l + width - m.r) / 2} y={h - 6} textAnchor="middle" fontSize="12" fill="var(--color-muted-ink)">Size of the planted gap (percentage points)</text>
        <line x1={m.l} x2={width - m.r} y1={y(power.null.any_main_flag_rate)} y2={y(power.null.any_main_flag_rate)} stroke="var(--color-border-strong)" strokeDasharray="2 4" />
        <text x={width - m.r + 6} y={y(power.null.any_main_flag_rate)} dominantBaseline="middle" fontSize="11" fill="var(--color-muted-ink)">flags with no gap</text>
        <path d={line("main")} fill="none" stroke="var(--color-primary)" strokeWidth="2.5" />
        <path d={line("robust")} fill="none" stroke="var(--color-stricter)" strokeWidth="2.5" strokeDasharray="7 5" />
        {power.curve.map((c) => (
          <g key={c.points}>
            <circle cx={x(c.points)} cy={y(c.main)} r="4.5" fill="var(--color-primary)" />
            <rect x={x(c.points) - 4} y={y(c.robust) - 4} width="8" height="8" fill="var(--color-stricter)" />
          </g>
        ))}
        <text x={width - m.r + 6} y={y(power.curve.at(-1)!.main)} dominantBaseline="middle" fontSize="12" fontWeight="600" fill="var(--color-primary)">flagged</text>
        <text x={width - m.r + 6} y={y(power.curve.at(-1)!.robust) + 14} dominantBaseline="middle" fontSize="12" fontWeight="600" fill="var(--color-stricter)">confirmed</text>
      </svg>
    </div>
  );
}
