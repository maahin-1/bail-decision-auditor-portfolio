import { scaleLinear } from "d3-scale";
import { pct } from "../../lib/format";

/** Stacked bar of a hand-read label audit with the required minimum marked. */
export function ThresholdBar({ correct, arguable, wrong, n, min }: { correct: number; arguable: number; wrong: number; n: number; min: number }) {
  const x = scaleLinear().domain([0, n]).range([0, 100]);
  return (
    <div>
      <div className="relative mt-6 h-7 w-full overflow-visible rounded-md border border-border-strong"
           role="img" aria-label={`${correct} of ${n} clearly correct, ${arguable} arguable, ${wrong} wrong; at least ${min} were required`}>
        <span className="absolute inset-y-0 left-0 bg-ok" style={{ width: `${x(correct)}%` }} />
        <span className="hatch absolute inset-y-0 bg-accent-soft" style={{ left: `${x(correct)}%`, width: `${x(arguable)}%` }} />
        <span className="absolute inset-y-0 bg-bad" style={{ left: `${x(correct + arguable)}%`, width: `${x(wrong)}%` }} />
        <span className="absolute -top-5 bottom-0 w-0.5 bg-ink" style={{ left: `${x(min)}%` }} />
        <span className="num absolute -top-6 -translate-x-1/2 whitespace-nowrap text-xs font-medium" style={{ left: `${x(min)}%` }}>required {min}</span>
      </div>
      <p className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-ink">
        <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-4 rounded-sm bg-ok" aria-hidden /><span className="num">{correct}</span> clearly correct</span>
        <span className="flex items-center gap-1.5"><i className="hatch inline-block h-3 w-4 rounded-sm border border-accent bg-accent-soft" aria-hidden /><span className="num">{arguable}</span> arguable</span>
        <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-4 rounded-sm bg-bad" aria-hidden /><span className="num">{wrong}</span> wrong</span>
      </p>
    </div>
  );
}

/** Grant rate with its 95% interval on a 0 to 100 percent axis (lookup result). */
export function IntervalBar({ rate, low, high }: { rate: number; low: number; high: number }) {
  const x = scaleLinear().domain([0, 1]).range([0, 100]);
  return (
    <div>
      <div className="relative h-10 w-full" role="img" aria-label={`Granted in ${pct(rate)} of these cases; 95% interval ${pct(low)} to ${pct(high)}`}>
        {[0, 0.25, 0.5, 0.75, 1].map((t) => <span key={t} className="absolute inset-y-0 w-px bg-border" style={{ left: `${x(t)}%` }} />)}
        <span className="absolute top-1/2 h-2 -translate-y-1/2 rounded-full bg-primary/30" style={{ left: `${x(low)}%`, width: `${x(high) - x(low)}%` }} />
        <span className="absolute top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full bg-primary ring-2 ring-white" style={{ left: `${x(rate)}%` }} />
      </div>
      <div className="num relative mt-1 h-4 text-xs text-muted-ink" aria-hidden>
        {[0, 0.25, 0.5, 0.75, 1].map((t) => <span key={t} className="absolute -translate-x-1/2" style={{ left: `${x(t)}%` }}>{pct(t)}</span>)}
      </div>
    </div>
  );
}
