import { Card, Chip, DataTable, type Tone } from "../../components/ui";
import type { Experiments, HistoricalExperiment } from "../../types";
import { useData } from "../../data";

const stateTone = (s: HistoricalExperiment["evidence_state"]): Tone => (s === "artifact_available" ? "info" : s === "historical_summary_only" ? "unchecked" : "failed");
const shownValue = (v: number): string => (Number.isInteger(v) ? v.toFixed(1) : String(Number(v.toPrecision(6))));

export function HistoricalPanel({ doc }: { doc: Experiments }) {
  const { bundle } = useData();
  return (
    <div className="historical-layout space-y-8">
      <Card data-reveal className="border-accent bg-accent-soft/40" aria-label="How to read these historical experiments">
        <p className="text-sm"><strong>Four separate experiment groups, never one leaderboard.</strong> Each used its own population, split and measure. The .715 lexical score
          of the first group and the .695 lexical score of the decision-calibration group belong to different experiments. These mixed-source scores must not be read as
          improvement or decline against the new development benchmark, which uses a different population, grouped cross-validation and a training-derived baseline.</p>
        <p className="mt-2 text-sm">A figure appears here only if it was read from a surviving result file or quoted from a surviving document and checked to be present in it. Where the original
          run artifacts are absent the figures are a written summary, marked as such. No missing figure was recreated.</p>
        {bundle.meta.public_snapshot && (
          <p className="mt-2 text-sm" data-public-evidence-note>Where a figure says it was read from a saved result file, that file is in the private research tree and is not part of this public
            repository. The quoted summaries are in <span className="num">docs/HISTORICAL_EVIDENCE.md</span>, which is.</p>
        )}
      </Card>
      {doc.historical.map((h) => (
        <Card key={h.id} data-reveal className="experiment-section" aria-labelledby={`h-${h.id}`}>
          <div className="flex flex-wrap items-start justify-between gap-2">
            <h2 id={`h-${h.id}`} className="text-lg">{h.group}</h2>
            <Chip tone={stateTone(h.evidence_state)} wrap>{h.state_label}</Chip>
          </div>
          <p className="mt-1 text-sm font-medium">{h.title}</p>
          <dl className="evidence-grid mt-4 grid grid-cols-1 gap-x-8 gap-y-2 text-sm sm:grid-cols-[9rem_1fr]">
            <dt className="font-medium">Task</dt><dd>{h.task}</dd>
            <dt className="font-medium">Population</dt><dd>{h.population}</dd>
            {h.date && (<><dt className="font-medium">Dated</dt><dd>{h.date}</dd></>)}
          </dl>
          <div className="mt-3">
            <DataTable caption={`Figures for ${h.group}`} rowKey={(f) => f.label} rows={h.figures}
              columns={[
                { key: "l", label: "Figure", render: (f) => f.label },
                { key: "v", label: "Value", align: "n", render: (f) => shownValue(f.value) },
                { key: "k", label: "Where it comes from", render: (f) => <span className="text-muted-ink">{f.kind}: {f.source}</span> },
              ]} />
          </div>
          <p className="mt-3 text-sm">{h.note}</p>
          {h.original_artifacts_absent.length > 0 && (
            <p className="mt-2 text-sm text-muted-ink">Original artifacts not present: {h.original_artifacts_absent.join(", ")}.</p>
          )}
          <p className="mt-2 text-sm text-muted-ink"><strong>Comparability.</strong> {h.comparability}</p>
          <p className="mt-1 text-xs text-muted-ink">{h.not_recreated}</p>
        </Card>
      ))}
    </div>
  );
}
