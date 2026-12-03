"""Error analysis, plots, model card and reproduction text for a finished run. Everything here is computed from recorded results;
it adds no new evaluation."""
from pathlib import Path

import numpy as np
import pandas as pd

from .models import vectorizers_of
from .scoring import CLASS_NAMES

SMALL_N = 30


def _slice_table(df: pd.DataFrame, column: str, top: int | None = None) -> list[dict]:
    rows = []
    values = df[column].astype(str).value_counts()
    keep = values.index[:top] if top else values.index
    for value in keep:
        part = df[df[column].astype(str) == value]
        rows.append({"value": value, "n": int(len(part)), "accuracy": float((part["pred"] == part["label"]).mean()),
                     "granted_share": float(part["label"].mean()), "predicted_granted_share": float(part["pred"].mean()),
                     "small_n": bool(len(part) < SMALL_N)})
    return rows


def error_analysis(oof: pd.DataFrame, meta: pd.DataFrame, nn_similarity: pd.Series, champion: str, final_pipeline, threshold: float) -> dict:
    """Concise analysis of the champion's out-of-fold predictions: error counts, slices of descriptive fields, a nearest-neighbour
    similarity slice, the most confident errors and the strongest word cues of the final fit. Slices with n < 30 are flagged: their
    rates are not stable and are shown only so that nothing is hidden."""
    df = oof[oof["model_id"] == champion].merge(meta, on="case_id", how="left")
    df = df.assign(nn_similarity=df["case_id"].map(nn_similarity))
    wrong = df[df["pred"] != df["label"]]
    out = {"model": champion, "n": int(len(df)), "errors": int(len(wrong)),
           "false_granted(true denied, predicted granted)": int(((df["label"] == 0) & (df["pred"] == 1)).sum()),
           "false_denied(true granted, predicted denied)": int(((df["label"] == 1) & (df["pred"] == 0)).sum()),
           "small_n_rule": f"slices with n < {SMALL_N} are flagged small_n and should not be interpreted"}
    slices = {}
    for column in ("court", "bail_type", "bail_cancellation_case", "crime_type"):
        if column in df.columns:
            slices[column] = _slice_table(df, column, top=8)
    if "decision_year" in df.columns:
        year = pd.to_numeric(df["decision_year"], errors="coerce")
        bins = pd.cut(year, [0, 2005, 2015, 2020, 3000], labels=["<=2005", "2006-2015", "2016-2020", ">=2021"]).astype(object).fillna("unknown")
        slices["decision_year"] = _slice_table(df.assign(decision_year_bin=bins), "decision_year_bin")
    sim = df["nn_similarity"]
    bucket = pd.cut(sim, [-1, 0.7, threshold, 2], labels=["<0.70", f"0.70-{threshold:.2f}", f">={threshold:.2f}"], right=False).astype(object)
    slices["nearest_training_similarity"] = _slice_table(df.assign(similarity_bucket=bucket.fillna("unknown")), "similarity_bucket")
    out["slices"] = slices
    confidence_error = (df["p_granted"] - df["label"]).abs()
    worst = df.assign(confidence_error=confidence_error)[df["pred"] != df["label"]].sort_values(
        ["confidence_error", "case_id"], ascending=[False, True]).head(10)
    out["most_confident_errors"] = [{"case_id": r.case_id, "source_label": CLASS_NAMES[int(r.label)], "p_granted": float(r.p_granted)}
                                    for r in worst.itertuples()]
    out["lexical_cues"] = _lexical_cues(final_pipeline)
    return out


def _lexical_cues(pipeline, top: int = 15) -> dict:
    """Strongest word-block coefficients of a fitted TF-IDF + logistic regression pipeline (class 1 = bail_granted). These are what
    the model leans on; a phrase that restates a decision would be a sign the input is not facts-only."""
    clf = pipeline.steps[-1][1]
    vecs = vectorizers_of(pipeline)
    if "tfidf_word" not in vecs or not hasattr(clf, "coef_"):
        return {"available": False, "reason": "the final pipeline has no word TF-IDF block with a linear classifier"}
    word_vec = vecs["tfidf_word"]
    names = list(word_vec.get_feature_names_out())
    coef = np.asarray(clf.coef_).ravel()
    offset = 0
    first = pipeline.steps[0][1]
    if hasattr(first, "transformer_list"):
        for name, sub in first.transformer_list:
            if name == "tfidf_word":
                break
            offset += len(sub.vocabulary_)
    word_coef = coef[offset:offset + len(names)]
    order = np.argsort(word_coef)
    return {"available": True, "positive_means": "bail_granted",
            "toward_bail_granted": [{"term": names[i], "coef": float(word_coef[i])} for i in order[::-1][:top]],
            "toward_bail_denied": [{"term": names[i], "coef": float(word_coef[i])} for i in order[:top]],
            "note": "word-block coefficients of the final refit; character features are not listed"}


def error_analysis_markdown(a: dict) -> str:
    lines = [f"# Error analysis: {a['model']} (combined out-of-fold predictions)", "",
             f"{a['errors']} of {a['n']} held-out predictions disagree with the source label: "
             f"{a['false_granted(true denied, predicted granted)']} predicted granted where the source says denied, "
             f"{a['false_denied(true granted, predicted denied)']} predicted denied where the source says granted.", "",
             f"Rates in slices with n < {SMALL_N} are flagged `small_n` and should not be interpreted. These are descriptive slices of "
             "development predictions, not tests of fairness or of any court difference.", ""]
    for name, rows in a["slices"].items():
        lines += [f"## {name}", "", "| value | n | accuracy | granted share | predicted granted | note |", "|---|---:|---:|---:|---:|---|"]
        for r in rows:
            lines.append(f"| {r['value']} | {r['n']} | {r['accuracy']:.3f} | {r['granted_share']:.3f} | {r['predicted_granted_share']:.3f} | "
                         f"{'small n' if r['small_n'] else ''} |")
        lines.append("")
    lines += ["## Most confident errors (case ids only)", "", "| case_id | source label | P(granted) |", "|---|---|---:|"]
    lines += [f"| {r['case_id']} | {r['source_label']} | {r['p_granted']:.3f} |" for r in a["most_confident_errors"]]
    cues = a["lexical_cues"]
    lines += ["", "## Lexical cues of the final refit", ""]
    if cues.get("available"):
        lines += ["Strongest word / bigram coefficients (word block only). A phrase that restates a decision would indicate that masking left "
                  "outcome wording in the input.", "",
                  "Toward bail_granted: " + ", ".join(f"`{c['term']}`" for c in cues["toward_bail_granted"]), "",
                  "Toward bail_denied: " + ", ".join(f"`{c['term']}`" for c in cues["toward_bail_denied"]), ""]
    else:
        lines += [cues.get("reason", "not available"), ""]
    return "\n".join(lines) + "\n"


def make_plots(metrics: dict, plots_dir) -> list[str]:
    """PNG plots of recorded results: per-fold macro-F1, combined out-of-fold confusion matrices, reliability of the models that
    produce graded probabilities. Returns the file names written."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plots_dir = Path(plots_dir)
    plots_dir.mkdir(parents=True, exist_ok=True)
    models = list(metrics["models"])
    written = []

    fig, ax = plt.subplots(figsize=(7, 4))
    for i, m in enumerate(models):
        values = [f["macro_f1"] for f in metrics["models"][m]["per_fold"]]
        ax.scatter([i] * len(values), values, color="#1f4e79", zorder=3)
        mean = metrics["models"][m]["aggregate"]["macro_f1"]["mean"]
        ax.hlines(mean, i - 0.25, i + 0.25, color="#b03a2e", zorder=2)
    ax.set_xticks(range(len(models)), models, rotation=15, ha="right")
    ax.set_ylabel("macro-F1 on held-out fold")
    ax.set_title("Per-fold macro-F1 (dots) and equal-weight mean (red)\ndevelopment/CV; variation across folds, not an interval", fontsize=9)
    ax.set_ylim(0, 1)
    fig.tight_layout()
    fig.savefig(plots_dir / "fold_macro_f1.png", dpi=130)
    plt.close(fig)
    written.append("fold_macro_f1.png")

    fig, axes = plt.subplots(1, len(models), figsize=(3.6 * len(models), 3.6), squeeze=False)
    for ax, m in zip(axes[0], models):
        matrix = np.array(metrics["models"][m]["pooled"]["confusion"]["matrix"])
        ax.imshow(matrix, cmap="Blues")
        for (r, c), v in np.ndenumerate(matrix):
            ax.text(c, r, str(v), ha="center", va="center", color="white" if v > matrix.max() / 2 else "black")
        ax.set_xticks([0, 1], ["denied", "granted"])
        ax.set_yticks([0, 1], ["denied", "granted"])
        ax.set_xlabel("prediction")
        ax.set_ylabel("source label")
        ax.set_title(m, fontsize=8)
    fig.suptitle("Combined out-of-fold confusion matrices", fontsize=9)
    fig.tight_layout()
    fig.savefig(plots_dir / "confusion_matrices.png", dpi=130)
    plt.close(fig)
    written.append("confusion_matrices.png")

    fig, ax = plt.subplots(figsize=(5, 5))
    ax.plot([0, 1], [0, 1], color="grey", linestyle="--", label="perfectly calibrated")
    for m in models:
        rows = [r for r in metrics["models"][m]["pooled"]["reliability"] if r["n"]]
        if len(rows) > 1:
            ax.plot([r["mean_predicted"] for r in rows], [r["observed_granted_share"] for r in rows], marker="o", label=m)
    ax.set_xlabel("mean predicted P(granted) in bin")
    ax.set_ylabel("observed share granted in bin")
    ax.set_title("Reliability of uncalibrated probabilities\n(combined out-of-fold; no calibration fitted)", fontsize=9)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(plots_dir / "reliability.png", dpi=130)
    plt.close(fig)
    written.append("reliability.png")
    return written


def model_card(manifest: dict, metrics: dict, selection: dict, verification: dict, dataset: dict, error_md_path: str = "error_analysis.md") -> str:
    champion = selection["champion"]
    rows = []
    for m, v in metrics["models"].items():
        a, p, t = v["aggregate"], v["pooled"], v["timing"]
        rows.append(f"| {m} | {a['macro_f1']['mean']:.3f} ({a['macro_f1']['min']:.3f}-{a['macro_f1']['max']:.3f}) | {a['accuracy']['mean']:.3f} | "
                    f"{p['macro_f1']:.3f} | {a['log_loss']['mean']:.3f} | {a['brier']['mean']:.3f} | {t['mean_fit_seconds']:.2f} | "
                    f"{t['mean_predict_seconds_per_fold']:.3f} |")
    pooled = metrics["models"][champion]["pooled"]
    ranking = selection["ranking"]
    margin = ""
    if len(ranking) > 1:
        runner = next(r["model"] for r in ranking if r["model"] != champion) if ranking[0]["model"] == champion else ranking[0]["model"]
        diffs = [c["macro_f1"] - r["macro_f1"] for c, r in zip(metrics["models"][champion]["per_fold"], metrics["models"][runner]["per_fold"])]
        sd = metrics["models"][champion]["aggregate"]["macro_f1"]["sd"]
        margin = (f"Margin of the champion over {runner}: {np.mean(diffs):+.4f} mean per-fold macro-F1; per-fold differences "
                  f"{', '.join(f'{d:+.3f}' for d in diffs)} ({sum(d > 0 for d in diffs)} of {len(diffs)} folds favour the champion). The champion's own "
                  f"fold-to-fold standard deviation is {sd:.4f}. A margin that small against that variation does not establish that the champion is "
                  "better than the runner-up; the rule picked it because it scored highest (or was simpler within the tie tolerance), not because the "
                  "difference was shown to be real.")
    fold_ok = verification["fold_pipeline_reload"]["all_match"]
    final_ok = verification["final_pipeline_replay"]["match"]
    return f"""# Model card: provisional champion `{champion}`

**Status: development/CV benchmark on previously exposed data. Not an untouched test, not verified legal accuracy, not a prediction service.**

## Purpose and intended use
An offline demonstration of one reproducible CPU workflow: data preparation, grouped evaluation, justified model selection, a saved fitted
pipeline, reload, offline batch replay and an evidence bundle. It measures agreement with the source annotation of the bail outcome in
Bail1200 records. It must not be used to predict, advise on or decide real cases, and it offers no endpoint that scores arbitrary text.

## Data
- Source: the current target-status table, validated mode; protocol `{manifest['protocol']['id']}` (sha256 `{manifest['protocol']['sha256'][:16]}`).
- Admitted: {dataset['rows_admitted']} source-annotated Bail1200 rows of {dataset['rows_in_table']} in the table; {dataset['rows_excluded_as_not_usable']} rows with a
  quarantined target were excluded ({dataset['excluded_by_status']}).
- Label: Bail1200's own outcome annotation (granted = class 1 / denied = class 0); counts {dataset['label_counts']}.
- Input: fact summary with outcome phrases masked. Masking removes known decision wording; {dataset['masking']['rows_still_containing_a_decision_word']} masked
  summaries still contain a decision word, and masking does **not** make the input facts-only.
- Groups: {dataset['groups']['n_groups']} groups of identical normalized input; {dataset['groups']['n_conflicting_label_groups']} groups with conflicting labels.

## Evaluation (five-fold stratified grouped cross-validation; seed {manifest['folds']['seed']})
| model | mean macro-F1 (min-max over folds) | mean accuracy | pooled macro-F1 | mean log loss | mean Brier | mean fit s | mean predict s / fold |
|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

Fold variation is shown as min-max; it is not a confidence interval. Probabilities are uncalibrated. Times were measured on one
machine ({manifest['environment']['processor'] or manifest['environment']['machine']}, {manifest['environment']['cpu_count']} logical CPUs, CPU only) and are indicative.

## Selection
{selection['reason']}. {selection['caveat'][0].upper() + selection['caveat'][1:]}.

{margin}

Champion combined out-of-fold result: accuracy {pooled['accuracy']:.3f}, macro-F1 {pooled['macro_f1']:.3f}, confusion matrix
{pooled['confusion']['matrix']} (rows: source label denied/granted; columns: prediction denied/granted).

## Saved pipelines and checks (kept distinct)
- Evaluated fold pipelines reload and reproduce their saved held-out predictions: **{'yes' if fold_ok else 'NO'}** (all models, all folds).
- The final champion refit on all admitted data reloads and reproduces its own recorded batch output: **{'yes' if final_ok else 'NO'}**.
  This is an engineering check on in-sample data; it says nothing about unseen cases.
- Artifacts are pickled scikit-learn pipelines. A pickle can execute code when loaded: load only after the SHA-256 in the run manifest matches.

## Limitations
- All data were seen in earlier work; the earlier 200-case test is consumed. Do not compare with the historical mixed-source .674/.715 figures.
- Selection and evaluation use the same folds, so the champion's score is optimistic to an unknown degree.
- Annotation noise, outcome cues remaining after masking, short summaries (median {dataset['text']['chars_median']:.0f} characters) and a single source limit what
  the scores can mean. No court, time or related-matter holdout was used; near-duplicate and shared-title diagnostics are descriptive.
- The labels are the dataset's annotations, not verified readings of the orders.
- The strongest word cues of the final fit are listed in `error_analysis.md`; any that restate a decision are evidence that masking left outcome
  wording in the input.

Error analysis: `{error_md_path}`. Reproduction commands: `REPRODUCE.txt`.
"""


def reproduce_text(manifest: dict, repo_relative_table: str, repo_relative_raw: str | None) -> str:
    raw = f" --raw-table {repo_relative_raw}" if repo_relative_raw else ""
    return f"""Reproduce run {manifest['run_id']} (protocol {manifest['protocol']['id']}).

Environment: python {manifest['environment']['python']}, scikit-learn {manifest['environment']['scikit_learn']}, numpy {manifest['environment']['numpy']},
pandas {manifest['environment']['pandas']}, scipy {manifest['environment']['scipy']}, joblib {manifest['environment']['joblib']}. CPU only.
Install the tested set:  python -m pip install -r requirements-benchmark-cpu.txt
Code revision: {manifest['code']['revision']}

1. Run (writes a new run directory under artifacts/experiments; needs the private target-status table):
   python scripts/run_dev_benchmark.py run --protocol experiments/dev_cv_bail1200_v1/protocol.json --table {repo_relative_table}{raw}

2. Verify a finished bundle (checksums, reload every fold pipeline, replay the final pipeline; offline, file to file):
   python scripts/run_dev_benchmark.py verify --run-dir artifacts/experiments/{manifest['protocol']['id']}/{manifest['run_id']}

Expected: the dataset, fold and configuration hashes in run_manifest.json match; predictions are identical run to run on the same library
versions (fit and predict times differ). A different scikit-learn version can change the fold assignment or the fitted weights.
"""
