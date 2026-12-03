"""Versioned validity assessments, built by a recipe so a clean checkout can reproduce or verify them.

An assessment never edits the experiment result it judges. It names that result by SHA-256, keeps its scores and numerical pass,
and records the validity gate and claim permission with reasons. The reasons here are computed from the result (and from how
the experiment was built); the recipe is deterministic, so the committed package in `assessments/` can be checked against a
regenerated copy. Order text and terms that could be names are not copied.
"""
import json
from pathlib import Path

from .verdict import make_verdict, sha256_file

LADDER_ASSESSED = "2026-11-11"
DECISION_WORDS = ("inclined", "absolute", "allowed", "rejected", "dismissed", "infructuous", "not fit", "not supported")
LADDER_INTENDED = ("Adding the start of the order text to court and offence type improves prediction of the outcome, which would "
                   "show that the facts of an order carry information about how it is decided.")


def ladder_assessment_v1(result: dict, source_name: str, source_sha256: str) -> dict:
    """The version-1 assessment of the larger-data classifier ladder, computed from its saved result."""
    numerical = bool(result.get("numerical_gate", result.get("bar_met")))
    tail_f1 = result["models"]["T_tail_control"]["macro_f1"]
    text_f1 = result["models"]["C_text_plus_structured"]["macro_f1"]
    structured_f1 = result["models"]["B_structured"]["macro_f1"]
    terms = [t for side in result["top_terms"].values() for t in side]
    found = sorted({w for w in DECISION_WORDS for t in terms if w in t})
    reasons = [
        f"Leakage control: a classifier reading only the end of the order reaches macro-F1 {tail_f1:.3f}, because the order's closing text states its outcome.",
        f"The start of the order is not reliably free of the outcome: among its {len(terms)} most influential terms, decision wording appears ({', '.join(found)}). A phrase mask is not a guarantee of outcome blindness.",
        f"The gain of the text model over court and offence type ({structured_f1:.3f} to {text_f1:.3f}) is therefore not evidence about facts.",
        "The train, validation and test split groups orders by identical start text, not by underlying matter, so related orders can fall on both sides.",
    ]
    return {
        "assessment_version": 1, "assessed": LADDER_ASSESSED, "experiment": "larger-data classifier ladder (v2)",
        "source": {"file": source_name, "sha256": source_sha256},
        "intended_interpretation": LADDER_INTENDED,
        **make_verdict(numerical, False, reasons),
        "historical": {"macro_f1": {k: round(v["macro_f1"], 4) for k, v in result["models"].items()},
                       "numerical_pass_recorded_as": "bar_met" if "bar_met" in result else "numerical_gate"},
        "note": "The original result is unchanged. Its scores and numerical pass stand as a record of what was measured; this assessment says what they do not show.",
    }


def render(assessment: dict) -> str:
    """Canonical text of an assessment file (what the committed package holds)."""
    return json.dumps(assessment, indent=2) + "\n"


def verify_package(package_path: Path, result_path: Path) -> list[str]:
    """Problems found when the committed package is checked against a local result file (empty = it reproduces byte for byte)."""
    problems = []
    package = json.loads(Path(package_path).read_text(encoding="utf-8"))
    actual = sha256_file(Path(result_path))
    if package["source"]["sha256"] != actual:
        problems.append(f"the result file is not the one the package names (package {package['source']['sha256'][:12]}, file {actual[:12]}); "
                        "a different result needs a new assessment version")
        return problems
    result = json.loads(Path(result_path).read_text(encoding="utf-8"))
    rebuilt = render(ladder_assessment_v1(result, package["source"]["file"], actual))
    if rebuilt != Path(package_path).read_text(encoding="utf-8"):
        problems.append("the recipe does not reproduce the committed package byte for byte")
    return problems
