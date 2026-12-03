import pandas as pd
import pytest

from bail_auditor.modeling.prepare import build_model_frame, mask_outcome_phrases


def _unified(rows):
    return pd.DataFrame(rows, columns=["case_id", "source_dataset", "fact_summary", "outcome"])


def test_mask_outcome_phrases_removes_outcome_wording_and_keeps_facts():
    text = "The accused sought relief. Bail was granted by the court. Custody lasted two years."
    masked = mask_outcome_phrases(text)
    assert "granted" not in masked.lower()
    assert "Custody lasted two years." in masked


def test_mask_outcome_phrases_handles_none_and_empty():
    assert mask_outcome_phrases("") == ""
    assert mask_outcome_phrases(None) == ""


def test_build_model_frame_maps_label_stratum_and_masks_text():
    df = _unified(
        [
            ("a", "bail1200", "Accused arrested. Bail granted.", "bail_granted"),
            ("b", "ildc", "Appeal heard.", "bail_denied"),
        ]
    )
    frame = build_model_frame(df, mode="historical")
    assert frame["label"].tolist() == [1, 0]
    assert frame["stratum"].tolist() == ["bail1200|1", "ildc|0"]
    assert "granted" not in frame.loc[0, "text"].lower()
    assert frame["case_id"].tolist() == ["a", "b"]


def test_build_model_frame_gives_repeated_texts_one_group_id():
    df = _unified(
        [
            ("a", "ildc", "Same  facts here.", "bail_granted"),
            ("b", "bail1200", "same facts here.", "bail_granted"),
            ("c", "ildc", "Other facts.", "bail_denied"),
        ]
    )
    frame = build_model_frame(df, mode="historical")
    assert frame.loc[0, "group_id"] == frame.loc[1, "group_id"]
    assert frame.loc[0, "group_id"] != frame.loc[2, "group_id"]


def test_build_model_frame_rejects_duplicate_case_ids():
    df = _unified(
        [("a", "ildc", "x", "bail_granted"), ("a", "ildc", "y", "bail_denied")]
    )
    with pytest.raises(ValueError, match="unique"):
        build_model_frame(df, mode="historical")


def test_build_model_frame_rejects_missing_columns_and_bad_outcomes():
    with pytest.raises(ValueError, match="missing"):
        build_model_frame(pd.DataFrame({"case_id": ["a"]}), mode="historical")
    with pytest.raises(ValueError, match="outcome"):
        build_model_frame(_unified([("a", "ildc", "x", "maybe")]), mode="historical")


def test_build_model_frame_groups_by_masked_text():
    df = _unified(
        [
            ("a", "ildc", "The accused was arrested in 2019. Bail granted.", "bail_granted"),
            ("b", "ildc", "The accused was arrested in 2019. Bail denied.", "bail_denied"),
            ("c", "ildc", "A wholly different matter.", "bail_denied"),
        ]
    )
    frame = build_model_frame(df, mode="historical")
    assert frame.loc[0, "text"] == frame.loc[1, "text"]
    assert frame.loc[0, "group_id"] == frame.loc[1, "group_id"]
    assert frame.loc[0, "group_id"] != frame.loc[2, "group_id"]


@pytest.mark.parametrize(
    "phrase, word",
    [
        ("bail is hereby granted", "granted"),
        ("bail was granted", "granted"),
        ("Bail granted.", "granted"),
        ("bail application was dismissed", "dismissed"),
        ("bail application was rejected", "rejected"),
        ("bail plea rejected", "rejected"),
        ("bail petition is dismissed", "dismissed"),
        ("petition was dismissed", "dismissed"),
        ("application is allowed", "allowed"),
        ("application was rejected", "rejected"),
        ("application for bail was rejected", "rejected"),
        ("application for bail is dismissed", "dismissed"),
        ("prayer for bail is rejected", "rejected"),
        ("petition for bail was allowed", "allowed"),
        ("plea for bail was refused", "refused"),
        ("the court granting bail", "granting"),
        ("refused bail", "refused"),
        ("denied the bail", "denied"),
        ("grant of bail", "grant"),
        ("denial of the bail", "denial"),
        ("refusal of anticipatory bail", "refusal"),
        ("enlarged on bail", "enlarged"),
        ("released on bail", "released"),
    ],
)
def test_mask_outcome_phrases_masks_decision_wording(phrase, word):
    masked = mask_outcome_phrases(f"Facts before. {phrase} Facts after.")
    assert word not in masked.lower()
    assert "Facts before." in masked and "Facts after." in masked


@pytest.mark.parametrize(
    "text",
    [
        "Entry is allowed only with a permit.",
        "He applied for bail in 2019 after his arrest.",
        "The accused remained in custody for two years.",
    ],
)
def test_mask_outcome_phrases_leaves_neutral_text(text):
    assert mask_outcome_phrases(text) == text


@pytest.mark.parametrize("unit", ["bail ", "application was ", "bail application was ", "refused "])
def test_mask_outcome_phrases_is_fast_on_adversarial_input(unit):
    import time

    text = unit * (20000 // len(unit))
    start = time.perf_counter()
    mask_outcome_phrases(text)
    assert time.perf_counter() - start < 2.0


def test_mask_outcome_phrases_treats_nan_and_none_as_empty():
    assert mask_outcome_phrases(float("nan")) == ""
    assert mask_outcome_phrases(None) == ""


def test_build_model_frame_nan_fact_summary_becomes_empty_text():
    frame = build_model_frame(
        _unified([
            ("a", "ildc", "The accused sought relief.", "bail_granted"),
            ("b", "ildc", float("nan"), "bail_denied"),
            ("c", "ildc", float("nan"), "bail_denied"),
        ]), mode="historical")
    assert frame.set_index("case_id").loc["b", "text"] == ""


def _targets_table():
    import pandas as pd
    from bail_auditor.ingestion.target_status import add_target_status
    unified = pd.DataFrame({
        "case_id": ["bail_1", "bail_2", "ildc_10"], "source_dataset": ["bail1200", "bail1200", "ildc"],
        "outcome": ["bail_granted", "bail_denied", "bail_granted"], "fact_summary": ["alpha one", "beta two", "gamma three"],
    })
    return add_target_status(unified, pd.DataFrame({"name": [10], "label": [1]}))


def test_mode_is_required_so_no_entry_point_can_reach_quarantined_targets_by_omission():
    import pytest
    with pytest.raises(TypeError):
        build_model_frame(_targets_table())                    # no default mode
    with pytest.raises(ValueError, match="mode must be"):
        build_model_frame(_targets_table(), mode="whatever")


def test_validated_mode_leaves_quarantined_rows_out_counts_them_and_labels_from_bail_target():
    import pytest
    from bail_auditor.ingestion.target_status import QuarantineError
    table = _targets_table()
    frame = build_model_frame(table, mode="validated")
    assert list(frame["case_id"]) == ["bail_1", "bail_2"] and list(frame["label"]) == [1, 0]
    policy = frame.attrs["target_policy"]
    assert policy["mode"] == "validated" and policy["excluded"] == 1 and policy["by_status"]["quarantined_inferred"] == 1
    with pytest.raises(QuarantineError):                        # a table with no target status cannot be used for a validated experiment
        build_model_frame(table.drop(columns=["bail_target_status"]), mode="validated")


def test_historical_mode_reproduces_the_original_frame_and_says_it_is_not_valid_evidence():
    frame = build_model_frame(_targets_table(), mode="historical")
    assert len(frame) == 3 and frame.attrs["target_policy"]["mode"] == "historical" and "not valid evidence" in frame.attrs["target_policy"]["note"]


def test_no_call_in_the_code_builds_a_model_frame_without_naming_its_mode():
    """Structural guard: every call of build_model_frame, build_experiment_frame or run_phase2 in src/ and scripts/ passes mode=."""
    import ast
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    offenders = []
    for folder in ("src", "scripts"):
        for path in (root / folder).rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                    if name in ("build_model_frame", "build_experiment_frame", "run_phase2") and not any(k.arg == "mode" for k in node.keywords):
                        offenders.append(f"{path.relative_to(root)}:{node.lineno} {name}")
    assert offenders == []


def test_validated_mode_refuses_a_table_that_claims_adjudication_without_human_backed_provenance():
    import pytest
    from bail_auditor.ingestion.target_status import ADJUDICATED, QuarantineError
    forged = _targets_table()
    forged.loc[forged.case_id == "ildc_10", ["bail_target", "bail_target_status"]] = ["bail_denied", ADJUDICATED]
    with pytest.raises(QuarantineError, match="missing provenance is never read as human"):
        build_model_frame(forged, mode="validated")
    historical = build_model_frame(forged, mode="historical")                # explicit historical reproduction is unchanged
    assert len(historical) == 3 and historical.attrs["target_policy"]["mode"] == "historical"
