"""Three separate verdicts for an experiment, so a numerical pass cannot be read as approval (spec 2026-11-11, step 3).

  numerical_gate     did the numerical threshold fixed in advance pass?
  data_validity_gate does the evaluation support its intended interpretation (no leakage, a fair split, the right target)?
  claim_allowed      both gates pass; only then may a report state the research claim.

A versioned assessment is written beside the original result and names it by hash. The original file is never edited:
its scores and its numerical pass stay as they were. An experiment with no assessment is treated as not valid, so the
absence of an assessment never permits a claim.
"""
import hashlib
import json
from pathlib import Path

GATE_KEYS = ("numerical_gate", "data_validity_gate", "claim_allowed")


class VerdictError(Exception):
    """An assessment is malformed, inconsistent with itself, or does not belong to the result it names."""


def make_verdict(numerical_gate: bool, data_validity_gate: bool | None, reasons: list) -> dict:
    """`data_validity_gate` None means not assessed, which never allows a claim."""
    allowed = bool(numerical_gate) and data_validity_gate is True
    verdict = {"numerical_gate": bool(numerical_gate), "data_validity_gate": data_validity_gate, "claim_allowed": allowed,
               "validity_reasons": [str(r) for r in reasons]}
    problems = check_verdict(verdict)
    if problems:
        raise VerdictError("; ".join(problems))
    return verdict


def check_verdict(v: dict) -> list:
    """Problems with a verdict (empty list = consistent). Applies to assessments and to what the dashboard bundle carries."""
    problems = []
    for key in ("numerical_gate", "claim_allowed"):
        if not isinstance(v.get(key), bool):
            problems.append(f"{key} must be true or false")
    validity = v.get("data_validity_gate")
    if validity is not None and not isinstance(validity, bool):
        problems.append("data_validity_gate must be true, false or null (not assessed)")
    if problems:
        return problems
    if v["claim_allowed"] != (v["numerical_gate"] and validity is True):
        problems.append("claim_allowed must be true only when both the numerical gate and the data-validity gate pass")
    reasons = v.get("validity_reasons")
    if not isinstance(reasons, list) or not all(isinstance(r, str) and r for r in reasons):
        problems.append("validity_reasons must be a list of non-empty strings")
    elif validity is not True and not reasons:
        problems.append("a validity gate that is false or not assessed needs at least one stated reason")
    if "bar_met" in v:
        problems.append("bar_met is not allowed here: it reads as approval; use numerical_gate with the validity gate")
    return problems


def sha256_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_assessment(path, source_path) -> dict:
    """The assessment, checked against the result it names. Raises VerdictError on any mismatch."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VerdictError(f"{Path(path).name}: cannot be read ({exc})") from exc
    for key in ("assessment_version", "experiment", "source", *GATE_KEYS, "validity_reasons"):
        if key not in doc:
            raise VerdictError(f"{Path(path).name}: missing {key!r}")
    if doc["source"].get("sha256") != sha256_file(source_path):
        raise VerdictError(f"{Path(path).name}: it was written for a different version of {Path(source_path).name} (hash differs)")
    problems = check_verdict(doc)
    if problems:
        raise VerdictError(f"{Path(path).name}: " + "; ".join(problems))
    source = json.loads(Path(source_path).read_text(encoding="utf-8"))
    original = source.get("numerical_gate", source.get("bar_met"))
    if original is not None and bool(original) != doc["numerical_gate"]:
        raise VerdictError(f"{Path(path).name}: the numerical gate does not match the original result")
    return doc
