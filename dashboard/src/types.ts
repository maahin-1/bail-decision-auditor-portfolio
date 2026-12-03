// Shapes of public/data/bundle.json, made by scripts/build_dashboard_data.py. Strings are pre-formatted, fixed-phrase
// prose from the Phase 4 view functions; the `chart` arrays hold raw numbers for the plots.

export type Verdict = "passed" | "failed" | "not_measured" | "info";

export interface ScorecardRow {
  check: string;
  measured: string;
  bar: string;
  verdict: Verdict;
  verdict_label: string;
  recorded: string;
}

export interface PowerRow {
  points: string;
  main: string;
  robust: string;
  main_width: number;
  robust_width: number;
}

export interface Overview {
  headline: string;
  limit: string;
  rows: ScorecardRow[];
  power: PowerRow[];
  n_robust: number;
  exclusions: { label: string; n: string }[];
  eligible: string;
  total: string;
  caveats: string[];
  unadjusted: string[];
  power_by_region: { heads: string[]; rows: { name: string; n: string; cells: string[] }[] };
}

export interface PowerCurve {
  curve: { points: number; main: number; robust: number }[];
  trials: number;
  null: { any_main_flag_rate: number; any_robust_flag_rate: number };
}

export interface DecisionArm {
  arm: string;
  form: "raw" | "val_platt";
  brier: number;
  log_loss: number;
  ece: number;
  macro_f1: number;
  accuracy: number;
  reliability: { bin: number; n: number; mean_confidence: number; observed_rate: number }[];
  vs_baseline: { difference: number; ci_low: number; ci_high: number } | null;
  verdict: string | null;
}
export interface Decision {
  label: string;
  split_sizes: { train: number; val: number; test: number };
  baseline_arm: string;
  min_brier_improvement: number;
  min_macro_f1: number;
  arms: DecisionArm[];
  bar_verdicts: Record<string, string>;
  caveats: string[];
  recorded: string;
}
export interface ReliabilitySection {
  scorecard: ScorecardRow[];
  power: PowerCurve;
  decision: Decision;
  calibration_record: Record<string, number | string>;
}

export interface Check {
  name: string;
  tested: boolean;
  n?: string;
  q: string;
  flagged: boolean;
  direction?: string;
}
export interface CaseRef {
  case_id: string;
  court: string;
  year: string;
  group: string;
}
export interface RegionView {
  name: string;
  slug: string;
  n: string;
  observed_grants: string;
  expected_grants: string;
  observed_rate: string;
  expected_rate: string;
  diff: string;
  direction: string;
  p: string;
  q: string;
  status: string;
  status_phrase: string;
  status_short: string;
  sentence: string;
  peeling: string;
  checks: Check[];
  stress: { name: string; kind: string; tested: boolean; flagged: boolean; diff: string; q: string }[];
  cases: CaseRef[] | null;
}
export interface RegionPoint {
  name: string;
  n: number;
  observed_rate: number;
  expected_rate: number;
  diff_pp: number;
  q: number | null;
  status: string;
  direction: string;
  reference_excluded: string | null;
}
export interface Regions {
  tested: RegionView[];
  untested: { name: string; n: string }[];
  min_cases: number;
  chart: RegionPoint[];
}

export interface GroupView {
  name: string;
  slug: string;
  n: string;
  grants: string;
  denials: string;
  grant_rate: string;
  regions: string;
  status: string;
  status_phrase: string;
  by_region: { name: string; slug: string | null; n: string }[];
}
export interface GroupPoint {
  group: string;
  crime_type: string;
  bail_type: string;
  n: number;
  grants: number;
  denials: number;
  grant_rate: number | null;
  low: number | null;
  high: number | null;
  regions: number;
  status: string;
}
export interface Groups {
  groups: GroupView[];
  n_insufficient: number;
  chart: GroupPoint[];
}

export interface Findings {
  flagged: RegionView[];
  later: { name: string; slug: string; test: string; diff: string; q: string; direction: string; date: string }[];
  n_robust: number;
}

export interface CourtView {
  name: string;
  n: string;
  observed_rate: string;
  expected_rate: string;
  diff: string;
  direction: string;
  q: string;
  status: string;
  status_short: string;
  status_phrase: string;
  reference: string;
  checks: { name: string; tested: boolean; q: string; flagged: boolean }[];
}
export interface External {
  headline: string;
  blocked_reason: string | null;
  label: { n: number; correct: number; arguable: number; wrong: number; min_correct: number; read_on: string; passed: boolean };
  min_gap: string;
  eligible: string;
  total: string;
  exclusions: { label: string; n: string }[];
  courts: CourtView[];
  power: PowerRow[];
  null_main: string;
  null_robust: string;
  trials: number;
  caveats: string[];
  data_hash_short: string;
  chart: { name: string; n: number; observed_rate: number; expected_rate: number; diff_pp: number; q: number | null; status: string }[];
}

export interface Method {
  config: { key: string; value: string }[];
  annotation: { crime_type: string; n: string; checkable: string; share: string }[];
  not_checked: string[];
  mismatches: number;
  tier_dropped: string;
  tier_unknown: { crime_type: string; n: string }[];
  exclusions: { label: string; n: string }[];
  eligible: string;
  total: string;
  posthoc: { title: string; date: string; file: string }[];
  history: { phase: string; date: string; source: string }[];
  data_hash: string;
  data_hash_short: string;
}

export interface LookupCase {
  id: string;
  court: string | null;
  year: number | null;
  outcome: "granted" | "denied";
}
export interface LookupCell {
  n: number;
  grants: number;
  low: number;
  high: number;
  idx: number[];
}
export interface Lookup {
  min_cell: number;
  any: string;
  separator: string;
  bands: string[];
  cases: LookupCase[];
  cells: Record<string, LookupCell>;
  n_decided: number;
  n_placed: number;
}

export interface LargerCourt {
  name: string;
  n: number;
  n_in_support: number;
  share_in_support: number;
  crude_rate: number;
  adjusted_rate: number;
  ci_low: number;
  ci_high: number;
  /** Interval that lets whole decision years vary; absent in older builds. */
  cluster_ci_low?: number;
  cluster_ci_high?: number;
  /** Share of this court's regular and anticipatory orders that carry a recorded granted or denied outcome. */
  labelled_share?: number;
}

export interface LadderModel {
  key: string;
  label: string;
  macro_f1: number;
  brier: number;
  ece: number;
  accuracy: number;
}

export interface Interval {
  difference: number;
  ci_low: number;
  ci_high: number;
}

export interface YearInterval {
  ci_low: number;
  ci_high: number;
  min_clusters: number;
}

export interface LargerSensitivity {
  label: string;
  courts: LargerCourt[];
  support: { used: number; total: number };
  spread: { point: number; ci_low: number; ci_high: number };
  cluster: YearInterval | null;
}

export interface LargerWider {
  label: string;
  courts: LargerCourt[];
  n_eligible: number;
  support: { used: number; total: number };
  spread: { point: number; ci_low: number; ci_high: number };
  cluster: YearInterval | null;
  min_labelled_share: number | null;
}

export interface SelectionCourt {
  name: string;
  recorded: number;
  unrecorded: number;
  n_sample: number;
  decided_share: number;
  labelled_only_rate: number;
  corrected_rate: number;
  ci_low: number;
  ci_high: number;
}

export interface LargerSelection {
  label: string;
  courts: SelectionCourt[];
  spread: { labelled_only: number; corrected: number };
  second_reader: { n: number; agree: number };
  indicative_only: boolean;
}

export interface GapVariant {
  id: string;
  label: string;
  gap_points: number;
  rates: Record<string, number>;
  order: string[];
  highest: string;
  lowest: string;
  strata_used: number | null;
  strata_total: number | null;
  same_order_as_main: boolean;
}

export interface LargerGapVariants {
  label: string;
  variants: GapVariant[];
  main_gap_points: number;
  range: { low: number; high: number };
}

export interface LargerReread {
  label: string;
  coverage: { name: string; before: number; after: number; gained: number }[];
  gap: { main_before: number; main_after: number; strict_before: number; strict_after: number };
  line_points: number;
}

export interface LargerPopulation {
  policy: string;
  description: string;
  limits: string[];
  eligible: number;
  excluded: Record<string, number>;
  unknown_in_frame: number;
  readings: { key: "earlier" | "screened" | "includes_unknown"; label: string; n: number; gap_points: number; unknown_admitted?: number }[];
  by_court: { name: string; screened: number; includes_unknown: number; earlier: number }[];
}

export interface Larger {
  label: string;
  n_eligible: number;
  courts: LargerCourt[];
  support: { used: number; total: number };
  spread: { point: number; ci_low: number; ci_high: number };
  cluster: YearInterval | null;
  sensitivity: LargerSensitivity | null;
  wider: LargerWider | null;
  selection: LargerSelection | null;
  gap_variants?: LargerGapVariants | null;
  reread?: LargerReread | null;
  population?: LargerPopulation | null;
  ladder: {
    note: string;
    n_test: number;
    test_grant_rate: number;
    models: LadderModel[];
    macro_f1_gain: Interval;
    brier_change: Interval;
    /** The numerical threshold fixed in advance. Not approval: see data_validity_gate and claim_allowed. */
    numerical_gate: boolean;
    /** Whether the evaluation supports its intended interpretation; null when no assessment is recorded. */
    data_validity_gate: boolean | null;
    /** True only when both gates pass. The only field that may license stating the research claim. */
    claim_allowed: boolean;
    validity_reasons: string[];
    assessment_version?: number;
    verdict: string;
  };
  caveats: string[];
}

export interface OrdersSummary {
  n: number;
  min_cell: number;
  base_url: string;
  dicts: { courts: string[]; categories: string[]; bail_types: string[]; outcomes: string[] };
}

/** [court, category, bail type, outcome] as dictionary indexes, then year, month, IPC section numbers, bucket path. */
export type OrderRow = [number, number, number, number, number, number, string, string];

export interface OrdersDoc extends OrdersSummary {
  release_id: string;
  rows: OrderRow[];
}

export interface SimilarCell {
  n: number;
  grants: number;
  low: number;
  high: number;
  rule_n?: number;
  recorded_only?: { n: number; grants: number };
  recorded_small?: boolean;
  strict?: { n: number; grants: number };
  strict_small?: boolean;
}

export interface Similar {
  min_cell: number;
  either: string;
  separator: string;
  label: string;
  status: string;
  /** What the 30-order minimum is: a display rule for this page, not a confidentiality guarantee. */
  scope: string;
  years: [number, number];
  rule_sample: { n: number; granted: number };
  courts: { name: string; labelled_share: number | null }[];
  categories: string[];
  bail_types: string[];
  cells: Record<string, SimilarCell>;
  gap: { low: number; high: number; main: number } | null;
  caveats: string[];
}

/** public/data experiments section: an allowlisted aggregate summary of the retained development benchmark
 *  (src/bail_auditor/dashboard/experiments.py). No record ids, texts, per-record results or models. */
export interface ExperimentModel {
  id: string;
  label: string;
  family: string;
  complexity_rank: number;
  description: string;
  fold_macro_f1: number[];
  fold_accuracy: number[];
  fold_majority_baseline_accuracy: number[];
  mean_macro_f1: number;
  min_macro_f1: number;
  max_macro_f1: number;
  sd_macro_f1: number;
  mean_accuracy: number;
  mean_brier: number;
  mean_log_loss: number;
  pooled: {
    accuracy: number;
    macro_f1: number;
    brier: number;
    log_loss: number;
    n: number;
    confusion: number[][];
    per_class: Record<"denied" | "granted", { precision: number; recall: number; f1: number; support: number }>;
  };
  reliability: { bin: number; n: number; mean_stated: number | null; observed_granted: number | null }[];
  timing: { mean_fit_seconds: number; mean_scoring_seconds_per_fold: number; mean_documents_per_second: number; note: string };
  undefined_precision_folds: number;
}

export interface HistoricalFigure {
  label: string;
  value: number;
  kind: string;
  source: string;
}
export interface HistoricalExperiment {
  id: string;
  group: string;
  title: string;
  date: string | null;
  task: string | null;
  population: string | null;
  evidence_state: "artifact_available" | "historical_summary_only" | "partially_available" | "missing";
  state_label: string;
  original_artifacts_absent: string[];
  figures: HistoricalFigure[];
  note: string;
  comparability: string;
  not_recreated: string;
}

export interface LabCondition {
  key: string;
  label: string;
  input: string;
  masking: string;
}

export interface Experiments {
  schema: string;
  kind: string;
  identity: {
    experiments_id: string;
    evidence_state: string;
    run_id: string;
    protocol_id: string;
    protocol_sha256: string;
    code_revision: string;
    frame_sha256: string;
    preprocessing_sha256: string;
    folds_sha256: string;
    models_config_sha256: string;
    table_sha256: string;
    bundle_manifest_sha256: string;
    bundle_files: number;
    registry_anchor_matches: boolean;
    verified_at_export: { bundle_integrity: boolean; fold_pipelines_reloaded: number; final_pipeline_replayed: boolean; pickles_loaded_only_after_integrity: boolean };
    environment: Record<string, string | number | boolean>;
    ladder_source_sha256: string;
    ladder_assessment_sha256: string;
    historical_spec_sha256: string;
  };
  benchmark: {
    title: string;
    evaluation_label: string;
    lead: string;
    limits: string[];
    reading_notes: string[];
    cohort: {
      rows_in_table: number;
      rows_admitted: number;
      excluded: { label: string; n: number }[];
      groups: number;
      repeated_input_groups: number;
      conflicting_label_groups: number;
      label_counts: { denied: number; granted: number };
      masked_rows_changed: number;
      masked_rows_with_decision_word: number;
      median_chars: number;
    };
    design: {
      n_splits: number;
      seed: number;
      scheme: string;
      primary_metric: string;
      tie_tolerance: number;
      selection_rule: string;
      folds: { fold: number; n_train: number; n_heldout: number; groups_heldout: number; denied: number; granted: number }[];
      steps: string[];
    };
    models: ExperimentModel[];
    selection: {
      champion: string;
      provisional: boolean;
      ranking: { model: string; mean_macro_f1: number }[];
      runner_up: string;
      margin_over_runner_up: number;
      per_fold_differences: number[];
      folds_favouring_champion: number;
      champion_fold_sd: number;
      tied_with_best: string[];
      rule: string;
      caveat: string;
    };
    final_refit: { model: string; fit_seconds: number; scoring_seconds_in_sample: number; rows: number; note: string };
    replay: {
      fold_pipelines_checked: number;
      fold_pipelines_match: boolean;
      max_abs_probability_difference: number;
      final_pipeline_match: boolean;
      final_kind: string;
      contract: string;
      note: string;
    };
    diagnostics: {
      near_duplicate: { threshold: number; held_out_cases_at_or_above: number; highest_similarity: number; note: string };
      shared_metadata: {
        title_values_shared: number;
        cases_sharing_title: number;
        cases_with_title_mate_in_other_fold: number;
        name_values_shared: number;
        cases_sharing_name: number;
        cases_with_name_mate_in_other_fold: number;
        note: string;
      };
      token_level_groups: { additional_merges: number; groups_spanning_folds: number; note: string };
      decision_wording_among_strongest_terms: { checked: number; found: number; terms: string[]; note: string };
    };
    not_available: string[];
  };
  historical: HistoricalExperiment[];
  leakage_lab: {
    title: string;
    lead: string;
    head_chars: number;
    tail_chars: number;
    conditions: LabCondition[];
    gates_explained: { gate: string; question: string; note: string }[];
    contrast: string;
    illustrations: { title: string; kind: string; assumption: string; failure: string; response: string }[];
    illustrations_note: string;
  };
}

export interface Bundle {
  overview: Overview;
  reliability: ReliabilitySection;
  regions: Regions;
  groups: Groups;
  findings: Findings;
  external: External;
  method: Method;
  /** Null in the public snapshot, which carries no per-record material (the lookup lists one entry per record). */
  lookup: Lookup | null;
  larger: Larger | null;
  orders: OrdersSummary | null;
  similar: Similar | null;
  /** Absent in builds made before the experiments page existed. */
  experiments?: Experiments | null;
  meta: { data_hash: string; sources: Record<string, string>; release: Release; evidence?: { experiments?: ExperimentsEvidence }; public_snapshot?: PublicSnapshot };
}

/** Present only in the public, aggregate-only snapshot (src/bail_auditor/dashboard/public_snapshot.py): its own identity, the build it was
 *  derived from, and what was removed. Every figure in it was measured on real data; nothing is synthetic. */
export interface PublicSnapshot {
  schema: string;
  snapshot_id: string;
  derived_from: { build_id: string; bundle_sha256: string; release_id: string; profile: string };
  removed: Record<string, string>;
  kept: string[];
  measured_on_real_data: string;
  inputs_note: string;
}

/** Identity of the experiments summary, kept apart from the analysis release id: adding it changes the build, not the analysis. */
export interface ExperimentsEvidence {
  id: string;
  run_id: string;
  protocol_sha256: string;
  file_sha256: string;
  note: string;
}

/** Identity of one build: the bundle, the manifest and the orders file must all carry the same id. */
export interface Release {
  id: string;
  /** "current": every section is present. "partial": some were left out on purpose, listed in `omitted`. "public": the aggregate-only
   *  snapshot, with the per-record sections removed on purpose (also listed in `omitted`). */
  profile: "current" | "partial" | "public";
  generation: string;
  omitted: string[];
}

export interface Manifest {
  build_id: string;
  bundle_sha256: string;
  bytes: number;
  release_id: string;
  profile: "current" | "partial" | "public";
  orders_sha256?: string;
  sources: Record<string, string>;
  evidence?: { experiments?: ExperimentsEvidence };
}
