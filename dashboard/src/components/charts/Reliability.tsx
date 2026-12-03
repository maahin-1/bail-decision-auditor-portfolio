import { useRef } from "react";
import { scaleLinear, scaleSqrt } from "d3-scale";
import type { DecisionArm } from "../../types";
import { ARM_LABEL, FORM_LABEL, pct } from "../../lib/format";
import { useWidth } from "../../lib/useWidth";

/** Reliability diagram: each dot is a bin of cases; on the diagonal means confidence matched the observed rate. */
export function ReliabilityDiagram({ arm, label }: { arm: DecisionArm; label?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const width = Math.min(useWidth(ref, 420), 460);
  const size = width, m = { t: 12, r: 12, b: 44, l: 48 };
  const x = scaleLinear().domain([0, 1]).range([m.l, size - m.r]);
  const y = scaleLinear().domain([0, 1]).range([size - m.b, m.t]);
  const r = scaleSqrt().domain([0, Math.max(...arm.reliability.map((b) => b.n))]).range([3, 14]);
  return (
    <div ref={ref} className="w-full max-w-[460px]">
      <svg width={size} height={size} role="img"
           aria-label={`Reliability diagram, ${label ?? `${ARM_LABEL[arm.arm] ?? arm.arm}, ${FORM_LABEL[arm.form] ?? arm.form}`}`}>
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line x1={m.l} x2={size - m.r} y1={y(t)} y2={y(t)} stroke="var(--color-border)" />
            <line y1={m.t} y2={size - m.b} x1={x(t)} x2={x(t)} stroke="var(--color-border)" />
            <text x={m.l - 8} y={y(t)} textAnchor="end" dominantBaseline="middle" className="num" fontSize="11" fill="var(--color-muted-ink)">{pct(t)}</text>
            <text x={x(t)} y={size - m.b + 18} textAnchor="middle" className="num" fontSize="11" fill="var(--color-muted-ink)">{pct(t)}</text>
          </g>
        ))}
        <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} stroke="var(--color-border-strong)" strokeDasharray="5 4" />
        <polyline fill="none" stroke="var(--color-primary)" strokeOpacity="0.5" strokeWidth="1.5"
                  points={arm.reliability.map((b) => `${x(b.mean_confidence)},${y(b.observed_rate)}`).join(" ")} />
        {arm.reliability.map((b) => (
          <circle key={b.bin} cx={x(b.mean_confidence)} cy={y(b.observed_rate)} r={r(b.n)} fill="var(--color-primary)" fillOpacity="0.8" stroke="white" strokeWidth="1.5">
            <title>{`Bin ${b.bin + 1}: ${b.n} cases, stated ${pct(b.mean_confidence)}, observed ${pct(b.observed_rate)}`}</title>
          </circle>
        ))}
        <text x={(m.l + size - m.r) / 2} y={size - 6} textAnchor="middle" fontSize="12" fill="var(--color-muted-ink)">Stated confidence of a grant</text>
        <text transform={`translate(12 ${(m.t + size - m.b) / 2}) rotate(-90)`} textAnchor="middle" fontSize="12" fill="var(--color-muted-ink)">Share actually granted</text>
      </svg>
    </div>
  );
}
