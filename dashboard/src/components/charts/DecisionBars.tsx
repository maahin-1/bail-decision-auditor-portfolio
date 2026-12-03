import { scaleLinear } from "d3-scale";
import type { DecisionArm } from "../../types";
import { armName, signed } from "../../lib/format";
import { AxisRow, ChartRow } from "../ui";

/** Improvement in Brier score over the baseline with a 95% interval. Right of zero is better than the baseline. */
export function DecisionBars({ arms, target }: { arms: DecisionArm[]; target: number }) {
  const rows = arms.filter((a) => a.vs_baseline);
  const lo = -0.14; // fixed window so one far-off model does not flatten the others; it is marked "off scale"
  const hi = Math.max(0.04, ...rows.map((a) => a.vs_baseline!.ci_high));
  const x = scaleLinear().domain([lo, hi]).range([0, 100]).clamp(true);
  return (
    <div role="list" aria-label="Brier score improvement over the baseline" className="text-sm">
      {rows.map((a) => {
        const d = a.vs_baseline!;
        const label = armName(a.arm, a.form);
        const good = d.difference >= target && d.ci_low > 0;
        const off = d.difference < lo;
        return (
          <ChartRow
            key={`${a.arm}-${a.form}`}
            role="listitem"
            ariaLabel={`${label}: ${signed(d.difference)} (interval ${signed(d.ci_low)} to ${signed(d.ci_high)})`}
            labelW="sm:w-64"
            valueW="sm:w-44"
            tall="h-8"
            label={<span className="block text-sm leading-tight">{label}</span>}
            value={<span className="num">{signed(d.difference)}<span className="block font-sans text-[11px] text-muted-ink">{good ? "meets the bar" : "does not meet the bar"}{off ? ", off scale" : ""}</span></span>}
            track={
              <>
                <span className="absolute inset-y-0 w-px bg-border-strong" style={{ left: `${x(0)}%` }} />
                <span className="absolute inset-y-0 w-px border-l-2 border-dashed border-accent" style={{ left: `${x(target)}%` }} />
                <span className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-ink/60" style={{ left: `${x(d.ci_low)}%`, width: `${x(d.ci_high) - x(d.ci_low)}%` }} />
                <span className={`absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rotate-45 border-2 ${good ? "border-ok bg-ok" : "border-stricter bg-card"}`} style={{ left: `${x(d.difference)}%` }} />
              </>
            }
          />
        );
      })}
      <div className="mb-6">
        <AxisRow labelW="sm:w-64" valueW="sm:w-44" ticks={
          <>
            {[-0.1, -0.05, 0].map((t) => (
              <span key={t} className="num absolute -translate-x-1/2" style={{ left: `${x(t)}%` }}>{t === 0 ? "0" : signed(t, 2)}</span>
            ))}
            <span className="num absolute top-4 -translate-x-1/2 whitespace-nowrap text-accent-ink" style={{ left: `${x(target)}%` }}>required {signed(target, 2)}</span>
          </>
        } />
      </div>
      <p className="mt-2 px-2 text-xs text-muted-ink">Filled diamond: meets the bar; hollow diamond: does not. Position is the change in Brier score against the recalibrated bag-of-words baseline; line: 95% interval; dashed line: the improvement required in advance. Left of zero is worse than the baseline.</p>
    </div>
  );
}
