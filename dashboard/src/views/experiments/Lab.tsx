import { Card, Chip, DataTable } from "../../components/ui";
import type { Bundle, Experiments } from "../../types";
import { int, num } from "../../lib/format";

const yesNo = (v: boolean | null) => (v === null ? "not assessed" : v ? "yes" : "no");

export function LabPanel({ bundle, doc }: { bundle: Bundle; doc: Experiments }) {
  const lab = doc.leakage_lab;
  const ladder = bundle.larger?.ladder ?? null;
  const cohort = doc.benchmark.cohort;
  const terms = doc.benchmark.diagnostics.decision_wording_among_strongest_terms;
  const byKey = new Map((ladder?.models ?? []).map((m) => [m.key, m]));
  return (
    <div className="lab-layout space-y-8">
      <Card data-reveal className="border-accent bg-accent-soft/40" aria-label="What this lab is">
        <p className="text-sm">{lab.lead}</p>
        <p className="mt-2 text-sm text-muted-ink">Nothing here is a new experiment. It re-reads controls that were already run and shows what each one was allowed to see. No facts-only score is claimed.</p>
      </Card>

      <Card data-reveal className="experiment-section">
        <h2 className="text-lg">Four input conditions, same task</h2>
        <p className="mt-1 text-sm text-muted-ink">{ladder ? ladder.note.replace(/\s*\(the eight above plus Rajasthan\)/, "") : "The text ladder is not part of this build."}</p>
        <div className="mt-3">
          <DataTable caption="Text ladder: what each model read, and how well it scored" rowKey={(c) => c.key} rows={lab.conditions}
            columns={[
              { key: "c", label: "Input condition", render: (c) => <span className="font-medium">{c.label}</span> },
              { key: "i", label: "What it read", render: (c) => c.input },
              { key: "mk", label: "Masking", render: (c) => c.masking },
              { key: "f1", label: "Macro-F1", align: "n", render: (c) => (byKey.has(c.key) ? num(byKey.get(c.key)!.macro_f1, 3) : "n/a"), sort: (c) => byKey.get(c.key)?.macro_f1 ?? -1 },
              { key: "acc", label: "Accuracy", align: "n", render: (c) => (byKey.has(c.key) ? num(byKey.get(c.key)!.accuracy, 3) : "n/a") },
            ]} />
        </div>
        {ladder && <p className="mt-3 text-xs text-muted-ink">Measured on {int(ladder.n_test)} held-out orders, {num(ladder.test_grant_rate * 100, 1)}% of them granted. Text was cut to the first {int(lab.head_chars)} and last {int(lab.tail_chars)} characters of each order.</p>}
      </Card>

      {ladder && (
        <Card data-reveal className="experiment-section" aria-labelledby="gates">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="gates" className="text-lg">Three gates, judged separately</h2>
            <Chip tone={ladder.claim_allowed ? "passed" : "failed"}>{ladder.claim_allowed ? "Claim allowed" : "Claim not allowed"}</Chip>
          </div>
          <div className="gate-grid mt-5 grid grid-cols-1 gap-6 md:grid-cols-3">
            {lab.gates_explained.map((g, i) => {
              const value = i === 0 ? ladder.numerical_gate : i === 1 ? ladder.data_validity_gate : ladder.claim_allowed;
              return (
                <div key={g.gate} className="border-t border-border pt-4">
                  <p className="text-sm font-semibold">{g.gate}: <span className="num">{yesNo(value)}</span></p>
                  <p className="mt-1 text-sm">{g.question}</p>
                  <p className="mt-1 text-xs text-muted-ink">{g.note}</p>
                </div>
              );
            })}
          </div>
          <p className="mt-3 text-sm">{ladder.verdict}</p>
          {ladder.validity_reasons.length > 0 && (
            <>
              <h3 className="mt-4 text-base font-semibold">Why a strong score failed the validity gate</h3>
              <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm">{ladder.validity_reasons.map((r) => <li key={r}>{r}</li>)}</ul>
            </>
          )}
        </Card>
      )}

      <Card data-reveal className="experiment-section">
        <h2 className="text-lg">The masked-summary benchmark is not facts-only either</h2>
        <p className="mt-2 text-sm">{lab.contrast}</p>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm">
          <li>{int(cohort.masked_rows_with_decision_word)} of {int(cohort.rows_admitted)} masked summaries still contain a decision word. The phrase mask removes known wording only.</li>
          <li>{terms.found} of the model's {terms.checked} strongest word cues {terms.found === 1 ? "is a decision word" : "are decision words"}{terms.terms.length ? ` (${terms.terms.map((t) => `“${t}”`).join(", ")})` : ""}.</li>
          <li>No court, time or related-matter holdout was used, and every record had been seen in earlier work, so these scores are development estimates.</li>
        </ul>
      </Card>

      <Card data-reveal className="experiment-section" aria-labelledby="illustrations">
        <h2 id="illustrations" className="text-lg">Failure modes, illustrated</h2>
        <p className="mt-1 text-sm text-muted-ink">{lab.illustrations_note}</p>
        <div className="illustration-grid mt-5 grid grid-cols-1 gap-x-8 gap-y-6 md:grid-cols-2">
          {lab.illustrations.map((x) => (
            <section key={x.title} className="min-w-0 border-t border-border pt-4" aria-label={`${x.title}, ${x.kind}`}>
              <div className="flex flex-wrap items-center gap-2"><h3 className="text-sm font-semibold">{x.title}</h3><Chip tone="info">{x.kind}</Chip></div>
              <dl className="mt-2 space-y-1 text-sm">
                <div><dt className="inline font-medium">Assumption: </dt><dd className="inline">{x.assumption}</dd></div>
                <div><dt className="inline font-medium">Failure: </dt><dd className="inline">{x.failure}</dd></div>
                <div><dt className="inline font-medium">System response: </dt><dd className="inline">{x.response}</dd></div>
              </dl>
            </section>
          ))}
        </div>
      </Card>
    </div>
  );
}
