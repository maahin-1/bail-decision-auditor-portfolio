import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import make_decision_data  # noqa: E402
import run_decision_experiment  # noqa: E402
from frames import build_decision_frame as make_frame  # noqa: E402


def write_data(tmp_path, mode="validated", name="d.csv"):
    """A decision CSV with its policy file, as make_decision_data.py writes them."""
    import hashlib
    data = tmp_path / name
    make_frame(n_train=300, n_val=80, n_test=120).to_csv(data, index=False)
    (tmp_path / (name + ".policy.json")).write_text(json.dumps({"mode": mode, "csv_sha256": hashlib.sha256(data.read_bytes()).hexdigest()}), encoding="utf-8")
    return data


def test_data_script_writes_only_the_five_columns(tmp_path):
    unified = pd.DataFrame({
        "case_id": [f"u{i}" for i in range(120)], "source_dataset": ["bail1200"] * 100 + ["ildc"] * 20,
        "fact_summary": [f"facts {i} of the matter" for i in range(120)],
        "outcome": ["bail_granted" if i % 3 else "bail_denied" for i in range(120)],
        "court": ["Secret High Court"] * 120, "region": ["X"] * 120, "offense_sections": ["302"] * 120,
    })
    src, out = tmp_path / "unified.csv", tmp_path / "out" / "decision_cases.csv"
    unified.to_csv(src, index=False)
    assert make_decision_data.main(["--historical", str(src), str(out)]) == 0
    written = pd.read_csv(out)
    assert list(written.columns) == ["case_id", "source_dataset", "split", "text", "label"]
    assert "Secret" not in out.read_text(encoding="utf-8")
    policy = json.loads((tmp_path / "out" / "decision_cases.csv.policy.json").read_text())
    assert policy["mode"] == "historical" and len(policy["csv_sha256"]) == 64


def test_data_script_in_the_default_mode_leaves_quarantined_ildc_rows_out_and_refuses_an_untyped_table(tmp_path):
    import pytest
    from bail_auditor.ingestion.target_status import QuarantineError, add_target_status
    unified = pd.DataFrame({
        "case_id": [f"bail_{i}" for i in range(100)] + [f"ildc_{i}" for i in range(20)], "source_dataset": ["bail1200"] * 100 + ["ildc"] * 20,
        "fact_summary": [f"facts {i} of the matter" for i in range(120)],
        "outcome": ["bail_granted" if i % 3 else "bail_denied" for i in range(120)],
    })
    raw = pd.DataFrame({"name": list(range(20)), "label": [1 if unified.outcome[100 + i] == "bail_granted" else 0 for i in range(20)]})
    src, out = tmp_path / "typed.csv", tmp_path / "out" / "decision_cases.csv"
    add_target_status(unified, raw).to_csv(src, index=False)
    assert make_decision_data.main([str(src), str(out)]) == 0
    written = pd.read_csv(out)
    assert len(written) == 100 and not written["case_id"].str.startswith("ildc").any()
    policy = json.loads((tmp_path / "out" / "decision_cases.csv.policy.json").read_text())
    assert policy["mode"] == "validated" and policy["excluded"] == 20
    plain = tmp_path / "plain.csv"
    unified.to_csv(plain, index=False)
    with pytest.raises(QuarantineError):
        make_decision_data.main([str(plain), str(tmp_path / "out2.csv")])


def test_an_experiment_refuses_data_without_a_matching_validated_policy(tmp_path, capsys):
    bare = tmp_path / "bare.csv"
    make_frame(n_train=300, n_val=80, n_test=120).to_csv(bare, index=False)
    assert run_decision_experiment.main(["--data", str(bare), "--out", str(tmp_path / "o")]) == 2
    assert "policy.json is missing" in capsys.readouterr().err
    hist = write_data(tmp_path, mode="historical", name="h.csv")
    assert run_decision_experiment.main(["--data", str(hist), "--out", str(tmp_path / "o")]) == 2
    assert "historical mode" in capsys.readouterr().err
    assert run_decision_experiment.main(["--data", str(hist), "--historical", "--out", str(tmp_path / "oh")]) == 0
    assert json.loads((tmp_path / "oh" / "decision_experiment.json").read_text())["environment"]["target_policy"]["mode"] == "historical"
    valid = write_data(tmp_path, name="v.csv")
    valid.write_text(valid.read_text() + "\n", encoding="utf-8")                      # changed after the policy was written
    assert run_decision_experiment.main(["--data", str(valid), "--out", str(tmp_path / "o")]) == 2
    assert "does not describe this CSV" in capsys.readouterr().err


def test_cli_runs_the_baseline_only_and_writes_one_aggregate_file(tmp_path, capsys):
    data = write_data(tmp_path)
    assert run_decision_experiment.main(["--data", str(data), "--out", str(tmp_path / "o")]) == 0
    files = sorted(p.name for p in (tmp_path / "o").iterdir())
    assert files == ["decision_experiment.json"]
    summary = json.loads(capsys.readouterr().out)
    assert set(summary["baseline"]) == {"brier", "ece", "macro_f1"} and summary["bar_verdicts"] == {}


def test_smoke_mode_is_labelled_and_written_to_a_different_file(tmp_path):
    data = write_data(tmp_path)
    assert run_decision_experiment.main(["--data", str(data), "--out", str(tmp_path / "o"), "--smoke"]) == 0
    report = json.loads((tmp_path / "o" / "decision_experiment_smoke.json").read_text(encoding="utf-8"))
    assert report["environment"]["smoke"] is True and report["split_sizes"] == {"train": 100, "val": 20, "test": 20}


def test_model_arms_are_refused_outside_colab_and_smoke_output_is_marked(tmp_path, capsys, monkeypatch):
    data = write_data(tmp_path)
    monkeypatch.setattr(run_decision_experiment, "on_colab", lambda: False)
    assert run_decision_experiment.main(["--data", str(data), "--arms", "laya_zero"]) == 2
    assert "Colab only" in capsys.readouterr().err
    assert run_decision_experiment.main(["--data", str(data), "--out", str(tmp_path / "o"), "--smoke"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["smoke"] is True and "NOT A RESULT" in summary["note"]


def test_unknown_arms_are_refused(tmp_path, capsys):
    data = tmp_path / "d.csv"
    make_frame(n_train=30, n_val=10, n_test=10).to_csv(data, index=False)
    assert run_decision_experiment.main(["--data", str(data), "--arms", "gpt5"]) == 2
    assert "REFUSED" in capsys.readouterr().err


def _typed_table():
    from bail_auditor.ingestion.target_status import add_target_status
    unified = pd.DataFrame({
        "case_id": [f"bail_{i}" for i in range(100)] + [f"ildc_{i}" for i in range(20)], "source_dataset": ["bail1200"] * 100 + ["ildc"] * 20,
        "fact_summary": [f"facts {i} of the matter" for i in range(120)],
        "outcome": ["bail_granted" if i % 3 else "bail_denied" for i in range(120)],
    })
    raw = pd.DataFrame({"name": list(range(20)), "label": [1 if unified.outcome[100 + i] == "bail_granted" else 0 for i in range(20)]})
    return add_target_status(unified, raw)


def test_the_export_refuses_a_csv_whose_adjudicated_rows_have_no_human_backed_provenance(tmp_path):
    import pytest
    from bail_auditor.ingestion.target_status import ADJUDICATED, QuarantineError
    table = _typed_table()
    # a CSV round trip, as the real pipeline reads it: status and target edited by hand, or written from a model file
    table.loc[table.case_id.isin(["ildc_0", "ildc_1"]), ["bail_target", "bail_target_status"]] = ["bail_granted", ADJUDICATED]
    src = tmp_path / "forged.csv"
    table.to_csv(src, index=False)
    out = tmp_path / "out" / "decision_cases.csv"
    with pytest.raises(QuarantineError, match="missing provenance"):
        make_decision_data.main([str(src), str(out)])
    assert not out.exists()                                                               # nothing was exported
    model = table.assign(adjudication_contract="adjudication_provenance_v1", adjudication_reviewer_kind="model",
                         adjudication_protocol_sha256="a" * 64, adjudication_evidence_sha256="b" * 64, adjudication_attestation_sha256="c" * 64)
    src2 = tmp_path / "model.csv"
    model.to_csv(src2, index=False)
    with pytest.raises(QuarantineError, match="reviewer kind other than human"):
        make_decision_data.main([str(src2), str(out)])
    assert not out.exists()


def test_the_export_accepts_rows_adjudicated_through_the_contract_and_records_the_provenance_in_the_policy(tmp_path):
    from bail_auditor.ingestion.target_status import CONTRACT, adjudication_digest, apply_adjudications
    adj = pd.DataFrame([{"case_id": "ildc_0", "adjudicated_bail_target": "bail_denied", "reviewer_kind": "human", "reviewer": "R1",
                         "adjudicated_on": "2026-12-01", "basis": "operative order", "protocol_id": "p", "protocol_sha256": "a" * 64,
                         "evidence_sha256": "b" * 64, "contract_version": CONTRACT}])
    record = {"contract_version": CONTRACT, "attester": "A", "attester_role": "reviewer", "attested_on": "2026-12-02", "statement": "I read them",
              "protocol_sha256": "a" * 64, "adjudication_sha256": adjudication_digest(adj), "rows": 1}
    src = tmp_path / "ok.csv"
    apply_adjudications(_typed_table(), adj, attestation=record).to_csv(src, index=False)
    out = tmp_path / "out" / "decision_cases.csv"
    assert make_decision_data.main([str(src), str(out)]) == 0
    policy = json.loads((tmp_path / "out" / "decision_cases.csv.policy.json").read_text())
    assert policy["kept"] == 101 and policy["excluded"] == 19 and policy["adjudication_provenance"]["rows"] == 1
    assert policy["adjudication_provenance"]["protocol_sha256"] == ["a" * 64]
