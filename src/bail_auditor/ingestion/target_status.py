"""Which bail targets may supervise a validated model, and where each came from (spec 2026-11-12, section B).

ILDC's own label is the court's decision on the appeal (as the dataset defines it). The loader turned label 1 into
"bail_granted" for every ILDC row that mentions bail; a bail keyword does not show that the appeal was an accused's bail
appeal or that "accepted" means bail granted. So that inference is kept (as `inferred_bail_target`) but quarantined: a
validated modeling frame takes only `source_annotated` rows (Bail1200's own annotation) and `adjudicated` rows (human-backed, see
below). The original table and every earlier result are untouched.

Provenance contract `adjudication_provenance_v1`. Three kinds of target evidence are kept apart:
  * source annotation: the dataset's own label (Bail1200). It needs no adjudication and exists only for non-ILDC sources.
  * provisional AI review: a model's candidate reading. It is never a target. It has its own schema (AI_MARKERS), is refused by
    `apply_adjudications`, and cannot make a row usable.
  * human-backed adjudication: a reviewer file whose every row declares reviewer_kind "human" with reviewer, date, basis, protocol
    identity (the SHA-256 of the frozen review plan) and evidence identity (the SHA-256 of the document that was read), plus an
    attestation record that binds the file's content hash and the protocol hash to a named attester and a statement.

The attestation does NOT authenticate a person. Metadata cannot: a name, a date and two hashes can be typed by anyone, and a file
written by a script can carry them. What the contract does is (1) keep a model's output, unknown provenance and missing provenance
off the human-backed path, so it cannot be reached by accident; (2) tie every adjudicated row to a named attester, a frozen protocol
and a document hash, so a later audit can ask that person and check the documents; (3) refuse a table whose status says
"adjudicated" but whose provenance columns are missing or inconsistent, such as a hand-edited CSV. Whether a person really read the
orders remains a procedural fact established by the people who ran the review.

Historical behaviour is explicit: `modeling.prepare.build_model_frame(..., mode="historical")` does not call this module and
reproduces an earlier run as it was, never as valid evidence. In validated mode a table from before this contract that has
"adjudicated" rows without provenance is refused; missing provenance is never read as human.
"""
import hashlib
import json
import re

import pandas as pd

SOURCE_ANNOTATED, QUARANTINED, ADJUDICATED = "source_annotated", "quarantined_inferred", "adjudicated"
USABLE = (SOURCE_ANNOTATED, ADJUDICATED)
VALID_TARGETS = ("bail_granted", "bail_denied")
ILDC_LABEL_MEANING = "ILDC decision label as the dataset defines it (1 = appeal accepted, 0 = rejected); not verified to mean bail granted or denied"

CONTRACT = "adjudication_provenance_v1"
HUMAN = "human"
AI_PROVISIONAL = "ai_provisional"
ADJUDICATION_COLUMNS = ["case_id", "adjudicated_bail_target", "reviewer_kind", "reviewer", "adjudicated_on", "basis",
                        "protocol_id", "protocol_sha256", "evidence_sha256", "contract_version"]
ATTESTATION_KEYS = ["contract_version", "attester", "attester_role", "attested_on", "statement", "protocol_sha256", "adjudication_sha256", "rows"]
PROVENANCE_COLUMNS = ["adjudication_contract", "adjudication_reviewer_kind", "adjudication_protocol_sha256", "adjudication_evidence_sha256",
                      "adjudication_attestation_sha256"]
# Fields that only an AI candidate file carries (see artifacts/review/ai_validation_*/ildc/ai_candidate_review.jsonl). A file with any of
# them is a provisional AI review, never a human adjudication file, whatever else it contains.
AI_MARKERS = ("reviewer_type", "ai_reviewer", "human_validated", "production_eligible", "independent_second_reader", "review_status",
              "provisional_proceeding_type", "candidate_binary_bail_target", "triage_flags")
NEW_COLUMNS = ["source_label", "inferred_bail_target", "bail_target", "bail_target_status", "bail_target_provenance"]
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class QuarantineError(Exception):
    """A validated modeling frame was built from rows whose bail target is not usable, or from a table without target status."""


class ProvenanceError(ValueError):
    """An adjudication does not meet the provenance contract: it is an AI candidate file, a reviewer kind is not human, a required
    identity is missing, or its attestation does not match its content."""


def add_target_status(unified: pd.DataFrame, ildc_raw: pd.DataFrame) -> pd.DataFrame:
    """Versioned copy of the unified table with the target columns. Every original column and row is kept."""
    if not unified["case_id"].is_unique:
        raise ValueError("case_id must be unique")
    if (ildc_raw.groupby("name")["label"].nunique() > 1).any():       # splits overlap; a repeat with another label is an integrity error
        raise ValueError("ILDC raw table has a name with conflicting labels")
    label = ildc_raw.drop_duplicates("name").set_index("name")["label"]
    out = unified.copy()
    is_ildc = out["source_dataset"] == "ildc"
    names = out.loc[is_ildc, "case_id"].str.removeprefix("ildc_")
    # ildc_to_unified wrote case_id = f"ildc_{name}"; the raw name may be numeric, so compare as text
    by_text = label.rename(index=str)
    raw = names.map(by_text)
    if raw.isna().any():
        raise ValueError(f"{int(raw.isna().sum())} ILDC rows have no raw label")
    loader_outcome = raw.astype(int).map({1: "bail_granted", 0: "bail_denied"})
    if (loader_outcome != out.loc[is_ildc, "outcome"]).any():
        raise ValueError("the loader's outcome disagrees with the raw ILDC label; the source table is not the one the loader built")
    out["source_label"] = pd.array([pd.NA] * len(out), dtype="Int64")
    out.loc[is_ildc, "source_label"] = raw.astype(int).to_numpy()
    out["inferred_bail_target"] = pd.Series([pd.NA] * len(out), dtype="object")
    out.loc[is_ildc, "inferred_bail_target"] = out.loc[is_ildc, "outcome"]
    out["bail_target"] = out["outcome"].where(~is_ildc, None)
    out["bail_target_status"] = pd.Series(SOURCE_ANNOTATED, index=out.index).where(~is_ildc, QUARANTINED)
    out["bail_target_provenance"] = pd.Series("Bail1200 annotation (source's own outcome)", index=out.index).where(
        ~is_ildc, "ILDC " + ILDC_LABEL_MEANING + "; loader inferred bail target; quarantined until adjudicated")
    return out


def _digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def adjudication_digest(adjudications: pd.DataFrame) -> str:
    """SHA-256 of the adjudication content (the contract columns only), independent of row order. The attestation names this hash."""
    rows = sorted([str(v).strip() for v in row] for row in adjudications[ADJUDICATION_COLUMNS].itertuples(index=False, name=None))
    return _digest(rows)


def attestation_digest(attestation: dict) -> str:
    """SHA-256 of the attestation record; stored on every adjudicated row so the record can be found and checked later."""
    return _digest({k: attestation[k] for k in ATTESTATION_KEYS})


def provisional_ai_reviews(candidates: pd.DataFrame) -> pd.DataFrame:
    """Validate a model's candidate file and return it labelled as a provisional AI review. The result is never a target: it has no
    bail_target, `apply_adjudications` refuses its columns, and nothing here can make a row usable. A file that claims human
    validation or production eligibility is refused, because a model cannot attest to either."""
    if "case_id" not in candidates.columns or "reviewer_type" not in candidates.columns:
        raise ProvenanceError("an AI candidate file needs case_id and reviewer_type")
    if not candidates["reviewer_type"].astype(str).str.strip().str.lower().eq("model").all():
        raise ProvenanceError("an AI candidate file must declare reviewer_type 'model' on every row")
    for flag in ("human_validated", "production_eligible"):
        if flag in candidates.columns and candidates[flag].astype(str).str.lower().isin(["true", "1", "yes"]).any():
            raise ProvenanceError(f"an AI candidate file cannot set {flag}: a model cannot attest to it")
    if candidates["case_id"].duplicated().any():
        raise ProvenanceError("an AI candidate file has a repeated case_id")
    out = candidates.copy()
    out["provenance_class"] = AI_PROVISIONAL
    out["eligible_as_target"] = False
    return out


def check_adjudications(adjudications: pd.DataFrame, attestation: dict) -> None:
    """Raise ProvenanceError unless the file meets the contract and the attestation matches it. Does not look at any table."""
    present_ai = [c for c in AI_MARKERS if c in adjudications.columns]
    if present_ai:
        raise ProvenanceError(f"this is an AI candidate file, not a human adjudication file (AI-only fields: {present_ai}); "
                              "a model's review cannot be applied as an adjudication")
    missing = [c for c in ADJUDICATION_COLUMNS if c not in adjudications.columns]
    if missing:
        raise ProvenanceError(f"adjudication file missing columns: {missing}")
    if adjudications["case_id"].duplicated().any():
        raise ProvenanceError("adjudication file has a repeated case_id")
    for column in ADJUDICATION_COLUMNS:
        if adjudications[column].isna().any() or (adjudications[column].astype(str).str.strip() == "").any():
            raise ProvenanceError(f"adjudication file has an empty {column}")
    kinds = adjudications["reviewer_kind"].astype(str).str.strip().str.lower()
    if not (kinds == HUMAN).all():
        raise ProvenanceError(f"only reviewer_kind '{HUMAN}' enters the human-backed path; found {sorted(set(kinds) - {HUMAN})}. "
                              "Model, unknown or missing provenance stays ineligible")
    if not (adjudications["contract_version"].astype(str).str.strip() == CONTRACT).all():
        raise ProvenanceError(f"contract_version must be {CONTRACT}")
    for column in ("protocol_sha256", "evidence_sha256"):
        if not adjudications[column].astype(str).str.strip().str.fullmatch(_SHA256).all():
            raise ProvenanceError(f"{column} must be a lowercase hex SHA-256 on every row")
    if not set(adjudications["adjudicated_bail_target"]) <= set(VALID_TARGETS):
        raise ProvenanceError("adjudicated_bail_target must be bail_granted or bail_denied")
    if not isinstance(attestation, dict):
        raise ProvenanceError("a human attestation record is required (see ATTESTATION_KEYS); a reviewer name alone does not suffice")
    absent = [k for k in ATTESTATION_KEYS if attestation.get(k) in (None, "")]
    if absent:
        raise ProvenanceError(f"the attestation lacks {absent}")
    if attestation["contract_version"] != CONTRACT:
        raise ProvenanceError(f"the attestation's contract_version must be {CONTRACT}")
    if attestation["adjudication_sha256"] != adjudication_digest(adjudications):
        raise ProvenanceError("the attestation does not match this adjudication file (content hash differs)")
    if attestation["rows"] != len(adjudications):
        raise ProvenanceError("the attestation names a different number of rows")
    protocols = set(adjudications["protocol_sha256"].astype(str).str.strip())
    if protocols != {attestation["protocol_sha256"]}:
        raise ProvenanceError("the protocol hash on the rows and in the attestation differ")


def apply_adjudications(table: pd.DataFrame, adjudications: pd.DataFrame, *, attestation: dict) -> pd.DataFrame:
    """Mark quarantined rows as human-backed adjudicated, under the provenance contract. `attestation` is required and keyword-only:
    there is no way to call this without one. Each row needs reviewer_kind 'human', reviewer, date, basis, protocol identity and
    evidence identity. Only quarantined rows qualify. The table's other columns, and the earlier labels, are kept."""
    check_adjudications(adjudications, attestation)
    status = table.set_index("case_id")["bail_target_status"]
    unknown = set(adjudications["case_id"]) - set(status.index)
    if unknown:
        raise ValueError(f"adjudication names {len(unknown)} case_ids not in the table")
    not_quarantined = [c for c in adjudications["case_id"] if status[c] != QUARANTINED]
    if not_quarantined:
        raise ValueError(f"{len(not_quarantined)} adjudicated rows are not quarantined rows")
    out = table.copy()
    for column in PROVENANCE_COLUMNS:
        if column not in out.columns:
            out[column] = pd.Series([pd.NA] * len(out), dtype="object")
    attest = attestation_digest(attestation)
    for row in adjudications.itertuples(index=False):
        i = out.index[out["case_id"] == row.case_id][0]
        out.loc[i, "bail_target"] = row.adjudicated_bail_target
        out.loc[i, "bail_target_status"] = ADJUDICATED
        out.loc[i, "bail_target_provenance"] = (
            f"human-backed adjudication ({CONTRACT}) by {row.reviewer} on {row.adjudicated_on} under protocol {row.protocol_id} "
            f"({row.protocol_sha256[:12]}), attested by {attestation['attester']} on {attestation['attested_on']}: {row.basis}")
        out.loc[i, "adjudication_contract"] = CONTRACT
        out.loc[i, "adjudication_reviewer_kind"] = HUMAN
        out.loc[i, "adjudication_protocol_sha256"] = row.protocol_sha256
        out.loc[i, "adjudication_evidence_sha256"] = row.evidence_sha256
        out.loc[i, "adjudication_attestation_sha256"] = attest
    return out


def _provenance_problems(table: pd.DataFrame) -> list[str]:
    """Reasons a table's usable rows could not have come through the contract. Empty when every usable row is sound."""
    problems = []
    status = table["bail_target_status"]
    if "source_dataset" in table.columns:
        forged = (status == SOURCE_ANNOTATED) & (table["source_dataset"] == "ildc")
        if forged.any():
            problems.append(f"{int(forged.sum())} ILDC rows are marked source_annotated; ILDC has no bail annotation of its own")
    adjudicated = table[status == ADJUDICATED]
    if len(adjudicated):
        missing = [c for c in PROVENANCE_COLUMNS if c not in table.columns]
        if missing:
            problems.append(f"{len(adjudicated)} rows are marked adjudicated but the table has no {missing}: missing provenance is never read as human")
        else:
            if not (adjudicated["adjudication_contract"].astype(str) == CONTRACT).all():
                problems.append(f"adjudicated rows do not all carry contract {CONTRACT}")
            if not (adjudicated["adjudication_reviewer_kind"].astype(str).str.lower() == HUMAN).all():
                problems.append("adjudicated rows include a reviewer kind other than human")
            for column in PROVENANCE_COLUMNS[2:]:
                if not adjudicated[column].astype(str).str.fullmatch(_SHA256).all():
                    problems.append(f"adjudicated rows have a missing or malformed {column}")
    return problems


def validated_rows(table: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Rows usable as supervision for a new validated experiment, and the counts removed by status. Refuses a table whose usable rows
    do not meet the provenance contract."""
    if "bail_target_status" not in table or "bail_target" not in table:
        raise QuarantineError("this table has no bail_target_status; build it with add_target_status first")
    problems = _provenance_problems(table)
    if problems:
        raise QuarantineError("; ".join(problems))
    usable = table["bail_target_status"].isin(USABLE)
    counts = table["bail_target_status"].value_counts().to_dict()
    kept = table[usable].reset_index(drop=True)
    if not set(kept["bail_target"]) <= set(VALID_TARGETS):
        raise QuarantineError("a usable row has no valid bail_target")
    report = {"rows": int(len(table)), "kept": int(usable.sum()), "excluded": int((~usable).sum()), "by_status": {k: int(v) for k, v in counts.items()}}
    adjudicated = kept[kept["bail_target_status"] == ADJUDICATED]
    if len(adjudicated):
        report["adjudication_provenance"] = {
            "contract": CONTRACT, "rows": int(len(adjudicated)),
            "protocol_sha256": sorted(set(adjudicated["adjudication_protocol_sha256"])),
            "attestation_sha256": sorted(set(adjudicated["adjudication_attestation_sha256"])),
            "note": "metadata does not authenticate a person; see ingestion.target_status"}
    return kept, report


def require_validated_targets(table: pd.DataFrame) -> None:
    """Raise if the table holds any row whose bail target is not usable (call after validated_rows)."""
    if "bail_target_status" not in table:
        raise QuarantineError("this table has no bail_target_status; build it with add_target_status first")
    problems = _provenance_problems(table)
    if problems:
        raise QuarantineError("; ".join(problems))
    bad = ~table["bail_target_status"].isin(USABLE)
    if bad.any():
        raise QuarantineError(f"{int(bad.sum())} rows have a quarantined bail target; take validated_rows() first")


def target_diff(old: pd.DataFrame, new: pd.DataFrame) -> dict:
    """Count differences between the original unified table and the versioned one (rows never change; usability does)."""
    if list(old["case_id"]) != list(new["case_id"]):
        raise ValueError("the versioned table does not have the same rows in the same order")
    kept, counts = validated_rows(new)
    by_source = {}
    for source, part in new.groupby("source_dataset"):
        by_source[str(source)] = {"rows": int(len(part)), "usable_as_validated_target": int(part["bail_target_status"].isin(USABLE).sum()),
                                  "quarantined": int((part["bail_target_status"] == QUARANTINED).sum()),
                                  "adjudicated": int((part["bail_target_status"] == ADJUDICATED).sum())}
    return {"rows_before": int(len(old)), "rows_after": int(len(new)), "validated_rows": counts, "by_source": by_source,
            "outcome_column_unchanged": bool((old["outcome"].reset_index(drop=True) == new["outcome"].reset_index(drop=True)).all())}
