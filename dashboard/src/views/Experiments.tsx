import { useSearchParams } from "react-router-dom";
import { useData } from "../data";
import { Card, Chip, PageHeader } from "../components/ui";
import { BenchmarkPanel } from "./experiments/Benchmark";
import { HistoricalPanel } from "./experiments/Historical";
import { LabPanel } from "./experiments/Lab";

const VIEWS = [
  { id: "benchmark", label: "Development benchmark (new)" },
  { id: "historical", label: "Historical experiments" },
  { id: "lab", label: "Leakage and robustness lab" },
] as const;
type ViewId = (typeof VIEWS)[number]["id"];

const short = (hash: string) => hash.slice(0, 12);

export function ExperimentsView() {
  const { bundle, manifest } = useData();
  const [params, setParams] = useSearchParams();
  const doc = bundle.experiments ?? null;
  const requested = params.get("view");
  const view: ViewId = VIEWS.some((v) => v.id === requested) ? (requested as ViewId) : "benchmark";

  if (!doc) {
    return (
      <>
        <PageHeader title="ML experiments" lead="Benchmark results and the experiments that came before them." />
        <Card data-reveal role="status">
          <p className="text-sm">This build has no experiments summary. Run <span className="num">python scripts/export_experiments.py</span>, then rebuild the data with
            <span className="num"> --experiments</span>, and reload. Nothing is shown here until the evidence has been verified.</p>
        </Card>
      </>
    );
  }
  const id = doc.identity;
  const evidence = bundle.meta.evidence?.experiments;
  return (
    <>
      <PageHeader
        title="ML experiments"
        lead="One reproducible development benchmark, the historical experiments kept apart from it, and the controls that show why a strong score can still fail its validity check."
      >
        <div className="experiment-status mt-4 flex flex-wrap gap-2">
          <Chip tone="info">Development / cross-validation</Chip>
          <Chip tone="pending">Previously exposed data</Chip>
          <Chip tone="passed">Evidence verified at export</Chip>
        </div>
      </PageHeader>

      <div role="group" aria-label="Experiment groups" className="experiment-tabs mb-8 grid grid-cols-1 gap-1 border-b border-border pb-2 sm:grid-cols-3">
        {VIEWS.map((v) => (
          <button
            key={v.id}
            type="button"
            aria-pressed={view === v.id}
            onClick={() => setParams(v.id === "benchmark" ? {} : { view: v.id }, { replace: true })}
            className={`experiment-tab min-h-11 rounded-md px-3 py-3 text-left text-sm font-medium transition-colors ${view === v.id ? "bg-muted text-primary" : "text-muted-ink hover:bg-muted hover:text-ink"}`}
          >
            {v.label}
          </button>
        ))}
      </div>

      <p className="sr-only" aria-live="polite" data-view-announcement>{`Showing ${VIEWS.find((v) => v.id === view)!.label}`}</p>

      {view === "benchmark" && <BenchmarkPanel doc={doc} />}
      {view === "historical" && <HistoricalPanel doc={doc} />}
      {view === "lab" && <LabPanel bundle={bundle} doc={doc} />}

      <details data-reveal className="experiment-disclosure mt-8 border-t border-border py-5">
        <summary className="cursor-pointer text-base font-semibold">Identities and where these numbers come from</summary>
        <p className="mt-3 text-sm">Four identities are kept apart. The <strong>application</strong> ({__APP_REVISION__}) is the commit the page code was built from. The <strong>analysis release</strong> ({bundle.meta.release.id}) names the inputs of the court comparison and is not changed by anything on this page.
          The <strong>experiments summary</strong> ({id.experiments_id}) is a hash of this page's own data. The <strong>data build</strong> ({manifest.build_id}) is the data file this page was served from, and it
          changes when either of the two data identities does; it does not change with the application.</p>
        <dl className="evidence-grid mt-5 grid grid-cols-1 gap-x-8 gap-y-2 text-sm sm:grid-cols-[14rem_1fr]">
          <dt className="font-medium">Run</dt><dd className="num break-all">{id.run_id}</dd>
          <dt className="font-medium">Protocol</dt><dd className="num">{id.protocol_id}, sha256 {short(id.protocol_sha256)}</dd>
          <dt className="font-medium">Code revision</dt><dd className="num">{short(id.code_revision)}</dd>
          <dt className="font-medium">Admitted-data hash</dt><dd className="num">{short(id.frame_sha256)}</dd>
          <dt className="font-medium">Fold assignment hash</dt><dd className="num">{short(id.folds_sha256)}</dd>
          <dt className="font-medium">Model configuration hash</dt><dd className="num">{short(id.models_config_sha256)}</dd>
          <dt className="font-medium">Run bundle manifest hash</dt><dd className="num">{short(id.bundle_manifest_sha256)} over {id.bundle_files} files; matches the registry copy: {id.registry_anchor_matches ? "yes" : "no"}</dd>
          <dt className="font-medium">Checked when exported</dt><dd>Bundle integrity {id.verified_at_export.bundle_integrity ? "passed" : "failed"}; {id.verified_at_export.fold_pipelines_reloaded} fold pipelines reloaded; final refit {id.verified_at_export.final_pipeline_replayed ? "replayed its recorded batch" : "did not replay its recorded batch"}.{id.verified_at_export.pickles_loaded_only_after_integrity ? " Saved files were opened only after the integrity check passed." : ""}</dd>
          <dt className="font-medium">Environment</dt><dd className="num">Python {String(id.environment.python)}, scikit-learn {String(id.environment.scikit_learn)}, numpy {String(id.environment.numpy)}, {id.environment.gpu_used ? "GPU used" : "CPU only"}</dd>
          {evidence && (<><dt className="font-medium">Summary file hash</dt><dd className="num">{short(evidence.file_sha256)}</dd></>)}
        </dl>
        <h3 className="mt-5 text-base font-semibold">Sources of the displayed figures</h3>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
          <li>Development benchmark scores: the private run bundle's metrics file. Recomputed at export from its saved out-of-fold results and required to match: per-fold and combined accuracy, macro-F1, Brier and log loss; fold means, spread and range; per-class precision, recall and F1; confusion matrices; reliability bins; and the majority-class baseline.</li>
          <li>Fold sizes, class counts, group counts and exclusions: the run's dataset and fold manifests, counted again from the fold assignment at export. Masking counts: the dataset manifest, not recounted.</li>
          <li>Champion, tie set and ranking: the run's selection record, required at export to match the recorded rule applied to the recomputed fold means. Margin and per-fold differences: computed from those per-fold scores.</li>
          <li>Replay figures: the run's verification, re-run at export. Timings, environment and the leakage diagnostics: copied from the verified bundle, not recomputed.</li>
          <li>Historical groups: result files that survive in this project, or written summaries quoted and checked at export; see each figure's source.</li>
          <li>Text-ladder scores and the three gates: the saved ladder result and its versioned validity assessment, shown on the Larger data set page as well.</li>
        </ul>
      </details>
    </>
  );
}
