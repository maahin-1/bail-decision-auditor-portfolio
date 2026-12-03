import { scaleLinear } from "d3-scale";
import type { LargerCourt } from "../../types";
import { int, pct } from "../../lib/format";
import { AxisRow, ChartRow } from "../ui";

const x = scaleLinear().domain([0.4, 1]).range([0, 100]).clamp(true);
const TICKS = [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1];

/** Grant rate per court after matching on offense type and bail type, with a 95% interval; the crude rate is a short bar. */
export function AdjustedRates({ courts }: { courts: LargerCourt[] }) {
  return (
    <div role="list" aria-label="Adjusted grant rate by court" className="text-sm">
      {courts.map((c) => (
        <ChartRow
          key={c.name}
          role="listitem"
          ariaLabel={`${c.name}: adjusted grant rate ${pct(c.adjusted_rate, 1)} (interval ${pct(c.ci_low, 1)} to ${pct(c.ci_high, 1)}); crude rate ${pct(c.crude_rate, 1)}; ${int(c.n_in_support)} of ${int(c.n)} orders in the comparison`}
          labelW="sm:w-40"
          valueW="sm:w-52"
          tall="h-8"
          label={<span className="block font-medium">{c.name}</span>}
          value={
            <span className="num block">
              {pct(c.adjusted_rate, 1)}
              <span className="block font-sans text-[11px] text-muted-ink">
                crude {pct(c.crude_rate, 1)}, {pct(c.share_in_support)} of orders compared
              </span>
            </span>
          }
          track={
            <>
              {TICKS.map((t) => (
                <span key={t} className="absolute inset-y-0 w-px bg-border" style={{ left: `${x(t)}%` }} />
              ))}
              <span className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-ink/60" style={{ left: `${x(c.ci_low)}%`, width: `${x(c.ci_high) - x(c.ci_low)}%` }} />
              <span className="absolute inset-y-1.5 w-1 -translate-x-1/2 bg-muted-ink" style={{ left: `${x(c.crude_rate)}%` }} />
              <span className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rotate-45 border-2 border-primary bg-primary" style={{ left: `${x(c.adjusted_rate)}%` }} />
            </>
          }
        />
      ))}
      <AxisRow
        labelW="sm:w-40"
        valueW="sm:w-52"
        ticks={TICKS.map((t) => (
          <span key={t} className="num absolute -translate-x-1/2" style={{ left: `${x(t)}%` }}>{pct(t)}</span>
        ))}
      />
      <p className="mt-2 px-2 text-xs text-muted-ink">
        Filled diamond: adjusted rate. Line: 95% interval. Short bar: crude rate without adjustment. The scale starts at 40%.
      </p>
    </div>
  );
}
