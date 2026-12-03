"""Build the data bundle the dashboard reads (design spec 2026-10-18 section 3).

Everything comes from the saved, hash-verified artifacts: the Phase 3 audit, the IBPS external check, the
decision-model experiment result and the unified case table the audit ran on. Prose comes from the Phase 4 view
functions (fixed phrases); this module adds raw numbers for the charts and the lookup cells. The finished bundle is
checked for forbidden keys and phrases before anything is written, and the manifest is written last.
"""
import hashlib
import json
import math
import os
from pathlib import Path

import pandas as pd

from ..audit.report import FORBIDDEN_KEYS, FORBIDDEN_PHRASES
from ..report import constants as C
from ..report.checks import EXTRA_FORBIDDEN_PHRASES
from ..report.loader import IntegrityError, load_artifacts
from ..report import views as V
from .experiments import SCHEMA as EXPERIMENTS_SCHEMA, experiments_id, public_problems
from .larger import build_larger_view
from .lookup import build_lookup, wilson_interval
from .orders import check_orders, orders_summary
from ..awsdata.verdict import check_verdict
from .release import CURRENT_GENERATION, release_id, sha256_file
from .similar import check_similar

DECISION_FILE = "decision_experiment.json"
DECISION_KEYS = ("label", "config", "split_sizes", "data_sha256", "baseline_arm", "arms", "bar_verdicts", "caveats")
CASE_FIELDS = {"id", "court", "year", "outcome"}          # lookup results
REGION_CASE_FIELDS = {"case_id", "court", "year", "group"}  # Phase 4 case table on flagged region pages
PHRASES = tuple(FORBIDDEN_PHRASES) + EXTRA_FORBIDDEN_PHRASES


class BundleError(Exception):
    """The bundle cannot be built or fails the framing checks; nothing is written."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _strict_json(path: Path) -> dict:
    def refuse(token):
        raise IntegrityError(f"{path.name}: non-finite JSON value {token}")

    try:
        return json.loads(path.read_text(encoding="utf-8"), parse_constant=refuse)
    except json.JSONDecodeError as exc:
        raise IntegrityError(f"{path.name}: not valid JSON ({exc})") from exc


def _finite(value):
    if isinstance(value, dict):
        return {str(k): _finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(v) for v in value]
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def load_decision(path) -> dict:
    """The decision-model experiment result: aggregates only, a real run (not a smoke run)."""
    doc = _strict_json(Path(path))
    absent = [k for k in DECISION_KEYS if k not in doc]
    if absent:
        raise IntegrityError(f"{Path(path).name} is missing keys: {absent}")
    if "environment" not in doc:
        raise IntegrityError(f"{Path(path).name} has no environment record")
    if str(doc["label"]).startswith("SMOKE") or doc["environment"].get("smoke"):
        raise IntegrityError("the decision-model result is a smoke run, not a result")
    return doc


# The experiment file's own caveats contain the word the framing check forbids, so the dashboard states its own.
DECISION_CAVEATS = (
    "Internal benchmark on masked fact summaries; it says nothing about any individual matter.",
    "The test split has 200 cases, so only large differences can be shown.",
    "Published accuracy and speed figures for these models were not verified.",
    "The open model's own documentation says its released checkpoints are over-confident, so it is also reported "
    "after recalibration on the validation split.",
    "Only the smaller open model was tested; the larger one needs more GPU memory than was available.",
)


def _decision_view(doc: dict) -> dict:
    arms = []
    for name, forms in doc["arms"].items():
        for form, m in forms.items():
            arms.append({
                "arm": name, "form": form, "brier": m["brier"], "log_loss": m["log_loss"], "ece": m["ece"],
                "macro_f1": m["macro_f1"], "accuracy": m["accuracy"], "reliability": m["reliability"],
                "vs_baseline": m.get("vs_baseline"), "verdict": m.get("verdict"),
            })
    cfg = doc["config"]
    return {"label": doc["label"], "split_sizes": doc["split_sizes"], "baseline_arm": doc["baseline_arm"],
            "min_brier_improvement": cfg["min_brier_improvement"], "min_macro_f1": cfg["min_macro_f1"],
            "arms": arms, "bar_verdicts": doc["bar_verdicts"], "caveats": list(DECISION_CAVEATS),
            "recorded": C.CALIBRATION["recorded"]}


def _regions_chart(art) -> list:
    out = []
    for row in art.regions.sort_values("diff_pp").itertuples(index=False):
        out.append({"name": row.region, "n": int(row.n), "observed_rate": row.observed_rate,
                    "expected_rate": row.expected_rate, "diff_pp": row.diff_pp, "q": row.q,
                    "status": row.status, "direction": row.direction,
                    "reference_excluded": None if pd.isna(row.reference_excluded) else row.reference_excluded})
    return out


def _groups_chart(art) -> list:
    out = []
    for row in art.group_overview.sort_values("group").itertuples(index=False):
        crime, _, bail = (part.strip() for part in row.group.partition("|"))
        enough = row.status == "ok" and row.n > 0
        low, high = wilson_interval(int(row.grants), int(row.n)) if enough else (None, None)
        out.append({"group": row.group, "crime_type": crime, "bail_type": bail, "n": int(row.n),
                    "grants": int(row.grants), "denials": int(row.denials),
                    "grant_rate": None if pd.isna(row.grant_rate) else row.grant_rate,
                    "low": low, "high": high, "regions": int(row.regions), "status": row.status})
    return out


def _power_curve(power: dict) -> dict:
    curve = [{"points": float(k) * 100, "main": v["main_power"], "robust": v["robust_power"]}
             for k, v in sorted(power["drops"].items(), key=lambda kv: float(kv[0]))]
    return {"curve": curve, "trials": power["trials"], "null": power["null"]}


def _external_chart(ext) -> list:
    return [{"name": r.region, "n": int(r.n), "observed_rate": r.observed_rate, "expected_rate": r.expected_rate,
             "diff_pp": r.diff_pp, "q": r.q, "status": r.status}
            for r in ext.courts.sort_values("diff_pp").itertuples(index=False)]


def check_bundle(bundle: dict) -> list:
    """Framing and structure problems (empty list = acceptable)."""
    problems = []

    def walk(node, path):
        if isinstance(node, dict):
            for key, value in node.items():
                if any(f in str(key).lower() for f in FORBIDDEN_KEYS):
                    problems.append(f"{path}/{key}: forbidden key")
                walk(value, f"{path}/{key}")
        elif isinstance(node, list):
            for i, value in enumerate(node):
                walk(value, f"{path}[{i}]")
        elif isinstance(node, str):
            low = node.lower()
            problems.extend(f"{path}: forbidden phrase {p!r}" for p in PHRASES if p in low)

    walk(bundle, "")
    for section, views in (("regions/tested", bundle["regions"]["tested"]), ("findings/flagged", bundle["findings"]["flagged"])):
        for view in views:
            for i, case in enumerate(view.get("cases") or []):
                if set(case) != REGION_CASE_FIELDS:
                    problems.append(f"{section}/{view['name']}/cases[{i}]: fields {sorted(case)} are not exactly "
                                    f"{sorted(REGION_CASE_FIELDS)}")
    ladder = (bundle.get("larger") or {}).get("ladder")
    if ladder:
        problems.extend(f"larger/ladder: {p}" for p in check_verdict(ladder))
        if ladder["numerical_gate"] and not ladder["claim_allowed"] and "not met" in ladder["verdict"].lower():
            problems.append("larger/ladder: the verdict says the bar was not met but the numerical gate is true")
    lk = bundle["lookup"]
    for i, case in enumerate(lk["cases"]):
        if set(case) != CASE_FIELDS:
            problems.append(f"lookup/cases[{i}]: fields {sorted(case)} are not exactly {sorted(CASE_FIELDS)}")
    for key, cell in lk["cells"].items():
        if cell["n"] < lk["min_cell"]:
            problems.append(f"lookup/cells/{key}: below the minimum cell size but present")
        if len(cell["idx"]) != cell["n"] or any(not 0 <= i < len(lk["cases"]) for i in cell["idx"]):
            problems.append(f"lookup/cells/{key}: case references do not match the cell count")
    return problems


def _experiments_section(experiments, larger) -> tuple:
    """(document, evidence record) for the public experiments summary, after re-checking it here: its allowlist, its own content hash, and
    that its text-ladder lab names the very ladder result and assessment this build shows. `experiments` is (document, path)."""
    doc, path = experiments
    problems = public_problems(doc)
    if problems:
        raise BundleError("the experiments summary is not public-safe: " + "; ".join(problems[:6]))
    if doc.get("schema") != EXPERIMENTS_SCHEMA:
        raise BundleError(f"the experiments summary has schema {doc.get('schema')!r}, expected {EXPERIMENTS_SCHEMA}")
    if doc["identity"]["experiments_id"] != experiments_id(doc):
        raise BundleError("the experiments summary does not match its own identity hash (edited after export?)")
    if larger:
        if doc["identity"]["ladder_source_sha256"] != _sha256(Path(larger[1])):
            raise BundleError("the experiments summary was exported against a different text-ladder result than this build shows")
        if len(larger) > 7 and larger[7] and doc["identity"]["ladder_assessment_sha256"] != _sha256(Path(larger[7])):
            raise BundleError("the experiments summary was exported against a different ladder assessment than this build shows")
    evidence = {"experiments": {"id": doc["identity"]["experiments_id"], "run_id": doc["identity"]["run_id"], "protocol_sha256": doc["identity"]["protocol_sha256"],
                                "file_sha256": _sha256(Path(path)),
                                "note": "Separate from the analysis release id: the benchmark evidence does not change any analysis result."}}
    return doc, evidence


def build_bundle(artifacts_dir, external_dir, decision_path, unified_csv, larger=None, orders=None, similar=None,
                 release=None, experiments=None) -> dict:
    """`similar` is (document, {source name: path}) from build_similar, or None. `experiments` is (document, path) of the public
    experiments summary (scripts/export_experiments.py), or None; it is embedded as bundle["experiments"] and its identity is recorded in
    meta.evidence, NOT in meta.sources, so the analysis release id is the same with or without it.

    `release` is {"profile": "current" | "partial", "omitted": [names], "sources": {name: path}} (extra inputs whose
    identity belongs in the release, such as the features tables). The release id is a hash of every input's hash; the
    bundle, the manifest and the orders file all carry it, and the page refuses a set whose ids differ.
    """
    art = load_artifacts(artifacts_dir, external_dir)
    decision_doc = load_decision(decision_path)
    unified_path = Path(unified_csv)
    if _sha256(unified_path) != art.report["data_sha256"]:
        raise IntegrityError("the unified case table is not the file the audit ran on (hash mismatch)")
    unified = pd.read_csv(unified_path)

    region_slugs = V.unique_slugs(art.regions["region"])
    group_slugs = V.unique_slugs(art.group_overview["group"])
    overview = V.scorecard_view(art)
    power = _power_curve(art.report["power"])
    bundle = {
        "overview": overview,
        "reliability": {
            "scorecard": overview["rows"], "power": power, "decision": _decision_view(decision_doc),
            "calibration_record": {k: v for k, v in C.CALIBRATION.items() if k != "source"},
        },
        "regions": {**V.regions_index_view(art, region_slugs), "chart": _regions_chart(art)},
        "groups": {**V.groups_index_view(art, group_slugs, region_slugs), "chart": _groups_chart(art)},
        "findings": V.findings_view(art, region_slugs),
        "external": {**V.external_view(art), "chart": _external_chart(art.external)},
        "method": V.method_view(art),
        "lookup": build_lookup(unified),
        "larger": build_larger_view(*larger) if larger else None,
        "orders": orders_summary(orders) if orders else None,
        "similar": similar[0] if similar else None,
    }
    evidence = {}
    if experiments:
        bundle["experiments"], evidence = _experiments_section(experiments, larger)
    else:
        bundle["experiments"] = None
    if orders:
        check_orders(orders)
    bundle = _finite(bundle)
    problems = check_bundle(bundle)
    if bundle["similar"]:
        problems += check_similar(bundle["similar"])
    if problems:
        raise BundleError("; ".join(problems[:10]))
    sources = {**{f"phase3/{k}": v for k, v in art.file_sha256.items()},
               **{f"external/{k}": v for k, v in art.external.file_sha256.items()},
               "decision_experiment.json": _sha256(Path(decision_path)), "unified_cases.csv": _sha256(unified_path)}
    if larger:
        sources["larger/standardized.json"] = _sha256(Path(larger[0]))
        sources["larger/ladder_v2.json"] = _sha256(Path(larger[1]))
        if len(larger) > 2 and larger[2]:
            sources["larger/sensitivity.json"] = _sha256(Path(larger[2]))
        if len(larger) > 3 and larger[3]:
            sources["larger/wider.json"] = _sha256(Path(larger[3]))
        if len(larger) > 4 and larger[4]:
            sources["larger/selection.json"] = _sha256(Path(larger[4]))
        if len(larger) > 5 and larger[5]:
            sources["larger/gap_variants.json"] = _sha256(Path(larger[5]))
        if len(larger) > 7 and larger[7]:
            sources["larger/ladder_assessment.json"] = _sha256(Path(larger[7]))
        if len(larger) > 8 and larger[8]:
            for name, path in larger[8].items():
                sources[f"larger/population_{name}.json"] = _sha256(Path(path))
        if len(larger) > 6 and larger[6]:
            for name, path in zip(("resections", "before_b", "before_a"), (larger[6][0], larger[6][1], larger[6][3])):
                sources[f"larger/reread_{name}.json"] = _sha256(Path(path))
    if similar:
        for name, path in similar[1].items():
            sources[f"similar/{name}"] = _sha256(Path(path))
    release = release or {"profile": "partial", "omitted": ["unspecified"], "sources": {}}
    for name, path in release.get("sources", {}).items():
        sources[name] = sha256_file(path)
    rid = release_id(sources)
    if orders is not None:
        orders["release_id"] = rid
    bundle["meta"] = {"data_hash": art.report["data_sha256"], "sources": dict(sorted(sources.items())),
                      "release": {"id": rid, "profile": release["profile"], "generation": CURRENT_GENERATION,
                                  "omitted": sorted(release.get("omitted", []))},
                      "evidence": evidence}
    return bundle


def _dump(doc: dict) -> bytes:
    return (json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False) + "\n").encode(
        "utf-8")


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def write_bundle(bundle: dict, out_dir, orders=None) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for stale in ("bundle.json", "manifest.json", "orders.json", "bundle.json.tmp", "manifest.json.tmp", "orders.json.tmp"):
        (out / stale).unlink(missing_ok=True)
    data = _dump(bundle)
    build_id = hashlib.sha256(data).hexdigest()[:16]
    _write_atomic(out / "bundle.json", data)
    manifest = {"build_id": build_id, "bundle_sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                "release_id": bundle["meta"]["release"]["id"], "profile": bundle["meta"]["release"]["profile"],
                "sources": bundle["meta"]["sources"]}
    if bundle["meta"].get("evidence"):
        manifest["evidence"] = bundle["meta"]["evidence"]       # presentation evidence, kept apart from the analysis sources
    if orders:
        odata = _dump(orders)
        _write_atomic(out / "orders.json", odata)
        manifest["orders_sha256"] = hashlib.sha256(odata).hexdigest()
    _write_atomic(out / "manifest.json", _dump(manifest))
    return manifest
