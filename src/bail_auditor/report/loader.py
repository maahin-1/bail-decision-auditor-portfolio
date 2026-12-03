import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd


class IntegrityError(Exception):
    """The saved Phase 3 artifacts cannot be trusted as one consistent audit run."""


REPORT_FILE = "consistency_report.json"
HASHED_FILES = ("groups.csv", "region_tests.csv", "group_overview.csv", "annotation_summary.csv",
                "annotation_mismatches.csv", "exclusions.json")
POSTHOC_FILES = ("posthoc_era.json", "posthoc_era_tests.csv", "posthoc_quality.json")
REQUIRED_REPORT_KEYS = ("config", "config_overridden", "data_sha256", "n_cases", "exclusions", "groups", "regions",
                        "insufficient_regions", "findings", "power", "annotation", "caveats", "outputs_sha256")


EXTERNAL_REPORT = "ibps_report.json"
EXTERNAL_HASHED = ("court_tests.csv", "group_overview.csv", "exclusions.json")
EXTERNAL_KEYS = ("label", "config", "counts", "courts", "findings", "label_audit", "power", "caveats",
                 "outputs_sha256", "data_sha256")


@dataclass(frozen=True)
class ExternalArtifacts:
    """The separate IBPS external check (never part of the pre-registered Phase 3 audit)."""

    directory: Path
    report: dict
    courts: pd.DataFrame
    file_sha256: dict


@dataclass(frozen=True)
class Artifacts:
    directory: Path
    report: dict
    regions: pd.DataFrame
    cases: pd.DataFrame
    group_overview: pd.DataFrame
    annotation_summary: pd.DataFrame
    annotation_mismatches: pd.DataFrame
    exclusions: dict
    era: dict
    era_tests: pd.DataFrame
    quality: dict
    file_sha256: dict
    external: "ExternalArtifacts | None" = None


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _strict_json(path: Path) -> dict:
    def refuse(token):
        raise IntegrityError(f"{path.name}: non-finite JSON value {token}")

    try:
        return json.loads(path.read_text(encoding="utf-8"), parse_constant=refuse)
    except json.JSONDecodeError as exc:
        raise IntegrityError(f"{path.name}: not valid JSON ({exc})") from exc


def _csv(path: Path) -> pd.DataFrame:
    # Only an empty field is missing: names such as "NA" or "None" must stay text.
    return pd.read_csv(path, keep_default_na=False, na_values=[""])


def load_external(directory) -> ExternalArtifacts:
    root = Path(directory)
    missing = [n for n in (EXTERNAL_REPORT,) + EXTERNAL_HASHED if not (root / n).exists()]
    if missing:
        raise IntegrityError(f"missing external-check files: {missing}")
    report = _strict_json(root / EXTERNAL_REPORT)
    absent = [k for k in EXTERNAL_KEYS if k not in report]
    if absent:
        raise IntegrityError(f"{EXTERNAL_REPORT} is missing keys: {absent}")
    for name in EXTERNAL_HASHED:
        if report["outputs_sha256"].get(name) != _sha256(root / name):
            raise IntegrityError(f"{name} does not match the hash recorded in {EXTERNAL_REPORT}")
    courts = _csv(root / "court_tests.csv")
    if sorted(courts["region"]) != sorted(c["region"] for c in report["courts"]):
        raise IntegrityError("court_tests.csv and the external report disagree on the tested courts")
    if report["label_audit"].get("reliable") is True and not report["label_audit"].get("correct"):
        raise IntegrityError("the external report calls its labels reliable without a recorded label audit")
    return ExternalArtifacts(directory=root, report=report, courts=courts,
                             file_sha256={n: _sha256(root / n) for n in (EXTERNAL_REPORT,) + EXTERNAL_HASHED})


def load_artifacts(directory, external_directory=None) -> Artifacts:
    root = Path(directory)
    missing = [n for n in (REPORT_FILE,) + HASHED_FILES + POSTHOC_FILES if not (root / n).exists()]
    if missing:
        raise IntegrityError(f"missing artifact files: {missing}")

    report = _strict_json(root / REPORT_FILE)
    absent = [k for k in REQUIRED_REPORT_KEYS if k not in report]
    if absent:
        raise IntegrityError(f"{REPORT_FILE} is missing keys: {absent}")
    if report["config_overridden"]:
        raise IntegrityError("the audit was run with overridden settings; it is not the pre-registered run")

    for name in HASHED_FILES:
        expected = report["outputs_sha256"].get(name)
        if expected is None or _sha256(root / name) != expected:
            raise IntegrityError(f"{name} does not match the hash recorded in {REPORT_FILE}")

    era = _strict_json(root / "posthoc_era.json")
    quality = _strict_json(root / "posthoc_quality.json")
    for name, doc in (("posthoc_era.json", era), ("posthoc_quality.json", quality)):
        if not str(doc.get("label", "")).startswith("POST HOC"):
            raise IntegrityError(f"{name} is not labelled as a post-hoc analysis")

    regions = _csv(root / "region_tests.csv")
    if sorted(regions["region"]) != sorted(r["region"] for r in report["regions"]):
        raise IntegrityError("region_tests.csv and the report disagree on the tested regions")

    exclusions = _strict_json(root / "exclusions.json")
    total = exclusions["eligible"] + sum(exclusions["excluded"].values())
    if total != exclusions["total"] or exclusions["total"] != report["n_cases"]:
        raise IntegrityError("eligible plus excluded cases do not add up to the number of cases")

    return Artifacts(
        directory=root,
        report=report,
        regions=regions,
        cases=_csv(root / "groups.csv"),
        group_overview=_csv(root / "group_overview.csv"),
        annotation_summary=_csv(root / "annotation_summary.csv"),
        annotation_mismatches=_csv(root / "annotation_mismatches.csv"),
        exclusions=exclusions,
        era=era,
        era_tests=_csv(root / "posthoc_era_tests.csv"),
        quality=quality,
        file_sha256={n: _sha256(root / n) for n in (REPORT_FILE,) + HASHED_FILES + POSTHOC_FILES},
        external=load_external(external_directory) if external_directory else None,
    )
