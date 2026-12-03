import { useRef } from "react";
import { scaleLinear } from "d3-scale";
import type { ExperimentModel } from "../../types";
import { num } from "../../lib/format";
import { useWidth } from "../../lib/useWidth";

/** Split a label into lines of at most `max` characters, breaking at spaces, so it never runs past the right edge of a phone-width chart. */
export function wrapLabel(label: string, max: number): string[] {
  const lines: string[] = [];
  let line = "";
  for (const word of label.split(" ")) {
    if (line && `${line} ${word}`.length > max) {
      lines.push(line);
      line = word;
    } else line = line ? `${line} ${word}` : word;
  }
  if (line) lines.push(line);
  return lines;
}

/** One dot per cross-validation fold for each model, with the equal-weight mean as a tick. The spread is variation across five
 *  folds, not a confidence interval; the data behind the picture is in the table the frame offers. */
export function FoldDots({ models, champion }: { models: ExperimentModel[]; champion: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const width = Math.min(useWidth(ref, 640), 760);
  const m = { t: 8, r: 16, b: 34, l: 12 };
  const lineH = 16;
  const perLine = Math.max(24, Math.floor((width - m.l - m.r) / 6.6));   // about 6.6 px per character at 12 px
  const rows = models.map((mod) => {
    const lines = wrapLabel(mod.label, perLine);
    if (mod.id === champion) lines.push("provisional champion");
    return { mod, lines };
  });
  let cursor = m.t;
  const placed = rows.map((r) => {
    const top = cursor;
    cursor += r.lines.length * lineH + 40;
    return { ...r, top, y: top + r.lines.length * lineH + 16 };
  });
  const height = cursor + m.b - 8;
  // the axis starts at 0.3 to 0.9 and widens in steps of 0.1 so that no fold score is ever drawn off the chart
  const all = models.flatMap((mod) => [...mod.fold_macro_f1, mod.min_macro_f1, mod.max_macro_f1, mod.mean_macro_f1]);
  const lo = Math.max(0, Math.min(0.3, Math.floor(Math.min(...all) * 10) / 10));
  const hi = Math.min(1, Math.max(0.9, Math.ceil(Math.max(...all) * 10) / 10));
  const ticks = Array.from({ length: Math.round((hi - lo) * 10) + 1 }, (_, i) => Math.round((lo + i / 10) * 10) / 10);
  const x = scaleLinear().domain([lo, hi]).range([m.l, width - m.r]);
  const summary = models.map((mod) => `${mod.label}: folds ${mod.fold_macro_f1.map((v) => num(v, 3)).join(", ")}, mean ${num(mod.mean_macro_f1, 3)}`).join("; ");
  return (
    <div ref={ref} className="w-full max-w-[760px]">
      <svg width={width} height={height} role="img" aria-label={`Macro-F1 on each of five held-out folds, by model. ${summary}`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={m.t} y2={height - m.b} stroke="var(--color-border)" />
            <text x={x(t)} y={height - m.b + 16} textAnchor="middle" className="num" fontSize="11" fill="var(--color-muted-ink)">{t.toFixed(1)}</text>
          </g>
        ))}
        {placed.map(({ mod, lines, top, y }) => {
          const isChampion = mod.id === champion;
          return (
            <g key={mod.id}>
              {lines.map((text, i) => (
                <text key={i} x={m.l} y={top + 12 + i * lineH} fontSize="12" fontWeight={isChampion ? 600 : 400} fill={i === lines.length - 1 && isChampion ? "var(--color-accent-ink)" : "var(--color-ink)"}>
                  {text}
                </text>
              ))}
              <line x1={x(mod.min_macro_f1)} x2={x(mod.max_macro_f1)} y1={y} y2={y} stroke="var(--color-border-strong)" strokeWidth="2" />
              {mod.fold_macro_f1.map((v, k) => (
                <circle key={k} cx={x(v)} cy={y} r="5" fill="var(--color-primary)" fillOpacity="0.8" stroke="white" strokeWidth="1.5">
                  <title>{`Fold ${k + 1}: macro-F1 ${num(v, 3)}`}</title>
                </circle>
              ))}
              <line x1={x(mod.mean_macro_f1)} x2={x(mod.mean_macro_f1)} y1={y - 12} y2={y + 12} stroke="var(--color-accent)" strokeWidth="2.5">
                <title>{`Mean of the five folds: ${num(mod.mean_macro_f1, 3)}`}</title>
              </line>
            </g>
          );
        })}
        <text x={(m.l + width - m.r) / 2} y={height - 4} textAnchor="middle" fontSize="12" fill="var(--color-muted-ink)">Macro-F1 on the held-out fold</text>
      </svg>
    </div>
  );
}
