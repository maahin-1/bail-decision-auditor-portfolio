import importlib.util
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("review_tool", ROOT / "scripts" / "review_tool.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def features():
    rows = []
    for court in ("A", "B"):
        for i in range(6):
            rows.append(dict(cnr=f"{court}{i}", court=court, bench="b", year=2022, decided=pd.Timestamp("2022-05-05"), cancellation_status="false" if i % 2 else "unknown",
                             mapped="granted", bail_type="regular"))                               # a real frame carries measurements; they must not reach the sheet
    return pd.DataFrame(rows)


def test_every_shipped_plan_template_is_unfrozen_and_cannot_be_frozen_until_a_reviewer_fills_it():
    for path in sorted((ROOT / "review_plans").glob("*.json")):
        plan = json.loads(path.read_text(encoding="utf-8"))
        assert "plan_sha256" not in plan and plan["per_stratum"] is None and plan["pass_rule"] is None and plan["approved_by"] is None, path.name
        assert tool.main(["freeze", str(path), "--date", "2026-12-01", "--out", str(path.parent / "never.json")]) == 2
        assert not (path.parent / "never.json").exists()


def test_freeze_then_draw_then_refuse_an_edited_plan_and_an_overwrite(tmp_path):
    plan = json.loads((ROOT / "review_plans" / "proceeding_type_v1.json").read_text(encoding="utf-8"))
    plan.update(per_stratum={"default": 2}, reserve_per_stratum=1, expected_margin_at_p=0.5, subgroup_minimum=2,
                pass_rule="set by the reviewer", abstain_rule="set by the reviewer", approved_by="domain reviewer")
    # the template names reviewer decisions of its own; with only the generic fields filled it must still refuse
    assert plan["also_required"] and all(plan[k] is None for k in plan["also_required"])
    only_generic = tmp_path / "generic.json"
    only_generic.write_text(json.dumps(plan), encoding="utf-8")
    assert tool.main(["freeze", str(only_generic), "--date", "2026-12-01", "--out", str(tmp_path / "no.json")]) == 2
    plan.update({k: "set by the reviewer" for k in plan["also_required"]})
    src = tmp_path / "plan.json"
    src.write_text(json.dumps(plan), encoding="utf-8")
    frozen = tmp_path / "run" / "plan.frozen.json"
    assert tool.main(["freeze", str(src), "--date", "2026-12-01", "--out", str(frozen)]) == 0
    assert tool.main(["freeze", str(src), "--date", "2026-12-01", "--out", str(frozen)]) == 2          # no overwrite
    frame = tmp_path / "features.parquet"
    features().to_parquet(frame, index=False)
    assert tool.main(["draw", str(frozen), "--frame", str(frame)]) == 0
    sample = pd.read_parquet(frozen.parent / "sample.parquet")
    assert set(sample["stratum"]) == {"A|2022|false", "A|2022|unknown", "B|2022|false", "B|2022|unknown"} and sample["order_uid"].str.startswith("o_").all()
    assert tool.main(["draw", str(frozen), "--frame", str(frame)]) == 2                                # a second draw never overwrites
    edited = json.loads(frozen.read_text(encoding="utf-8"))
    edited["seed"] += 1
    other = tmp_path / "other" / "plan.frozen.json"
    other.parent.mkdir()
    other.write_text(json.dumps(edited), encoding="utf-8")
    assert tool.main(["draw", str(other), "--frame", str(frame)]) == 2                                 # edited after freezing


def test_validate_and_score_refuse_a_model_read_sheet(tmp_path):
    sheet, key = tool.annotation.make_sheet(pd.DataFrame({"order_uid": ["o_1"], "stratum": ["A|false"], "is_reserve": [False],
                                                          "order_excerpt": ["t"], "document_ref": ["p"]}), "ab" * 32, "cd" * 32)
    sheet.loc[0, ["proceeding_type", "reviewer_id", "reviewer_kind", "reviewed_on", "full_document_used"]] = ["bail_cancellation", "m1", "model", "2026-12-01", "yes"]
    path = tmp_path / "sheet.csv"
    sheet.to_csv(path, index=False)
    key.to_csv(tmp_path / "key.csv", index=False)
    assert tool.main(["validate", str(path)]) == 0
    assert tool.main(["validate", str(path), "--require-human"]) == 1
    frame = tmp_path / "f.parquet"
    pd.DataFrame({"cnr": ["x"], "decided": [pd.Timestamp("2022-05-05")], "bench": ["b"], "r": ["false"]}).to_parquet(frame, index=False)
    assert tool.main(["score", str(path), "--frame", str(frame), "--field", "proceeding_type", "--reference-column", "r"]) == 2


def test_the_proceeding_type_plan_samples_cue_negative_orders_with_court_and_year_coverage():
    plan = json.loads((ROOT / "review_plans" / "proceeding_type_v1.json").read_text(encoding="utf-8"))
    assert plan["strata_columns"] == ["court", "year", "cancellation_status"]
    assert "cue-negative" in plan["purpose"] and "cannot measure its misses" in plan["purpose"]


def _frozen_plan(tmp_path, name="run", **override):
    plan = json.loads((ROOT / "review_plans" / "proceeding_type_v1.json").read_text(encoding="utf-8"))
    plan.update(per_stratum={"default": 2}, reserve_per_stratum=1, expected_margin_at_p=0.5, subgroup_minimum=2,
                pass_rule="synthetic", abstain_rule="synthetic", approved_by="synthetic", **override)
    plan.update({k: "synthetic" for k in plan["also_required"]})
    src = tmp_path / f"{name}_plan.json"
    src.write_text(json.dumps(plan), encoding="utf-8")
    frozen = tmp_path / name / "plan.frozen.json"
    assert tool.main(["freeze", str(src), "--date", "2026-12-01", "--out", str(frozen)]) == 0
    return frozen


def _frame_file(tmp_path, name="frame.parquet"):
    from bail_auditor.awsdata.identity import add_order_uid
    f = add_order_uid(features()).assign(path=lambda d: "p/" + d["cnr"] + ".pdf", document_ref=lambda d: "ref/" + d["cnr"])
    path = tmp_path / name
    f.to_parquet(path, index=False)
    return path, f


def test_the_full_flow_draw_sheet_ledger_and_scoring_with_lineage_and_ontology(tmp_path, monkeypatch, capsys):
    frozen = _frozen_plan(tmp_path)
    frame_path, frame = _frame_file(tmp_path)
    assert tool.main(["draw", str(frozen), "--frame", str(frame_path)]) == 0
    run = frozen.parent
    report = json.loads((run / "sample_report.json").read_text())
    assert report["algorithm"] == "hash_rank_v1" and len(report["sample_id"]) == 64 and report["frame"]["rows"] == 12
    sample = pd.read_parquet(run / "sample.parquet")
    first_primary = sample[~sample.is_reserve].sort_values("rank_in_stratum").iloc[0]["path"]
    monkeypatch.setattr(tool, "excerpt", lambda path: "[order file unreadable]" if path == first_primary else "text of the order")
    assert tool.main(["sheet", str(frozen)]) == 0
    assert tool.main(["sheet", str(frozen)]) == 2                                                    # never overwritten
    assert tool.main(["ledger", str(frozen)]) == 0
    ledger = json.loads((run / "ledger.json").read_text())
    assert ledger["counts"]["primary_unusable"] == 1 and ledger["counts"]["reserve_activated"] == 1 and ledger["sample_id"] == report["sample_id"]
    assert tool.main(["ledger", str(frozen)]) == 2                                                   # never overwritten
    # a human reads every active item
    sheet = pd.read_csv(run / "sheet_blank.csv", dtype=str, keep_default_na=False)
    key = pd.read_csv(run / "key.csv", dtype=str, keep_default_na=False)
    active = key[key["order_uid"].isin(ledger["active"])]
    for r in active.itertuples():
        sheet.loc[sheet["item_id"] == r.item_id, ["proceeding_type", "multiple_or_partial_result", "reviewer_id", "reviewer_kind", "reviewed_on", "full_document_used"]] = [
            "bail_cancellation" if r.order_uid.endswith("0") else "bail_application_regular", "no", "R1", "human", "2026-12-02", "yes"]
    done = run / "sheet_R1.csv"
    sheet.to_csv(done, index=False)
    capsys.readouterr()
    assert tool.main(["score", str(done), "--frame", str(frame_path), "--screen-column", "cancellation_status", "--ontology", "proposed_v1"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ontology"]["status"].startswith("proposed") and out["accounting"]["active_reviewed_by_human"] == len(ledger["active"])
    assert out["accounting"]["labelled_but_inactive_excluded"] == 0 and out["human_rows_only"] is True
    # the raw incompatible comparison and an ontology-less screen are refused
    assert tool.main(["score", str(done), "--frame", str(frame_path), "--field", "proceeding_type", "--reference-column", "cancellation_status"]) == 2
    assert "incompatible label spaces" in capsys.readouterr().err
    assert tool.main(["score", str(done), "--frame", str(frame_path), "--screen-column", "cancellation_status"]) == 2
    # a frame whose content changed (same order ids) is refused
    changed = frame.copy()
    changed.loc[changed.index[0], "year"] = 2030
    changed_path = tmp_path / "changed.parquet"
    changed.to_parquet(changed_path, index=False)
    assert tool.main(["score", str(done), "--frame", str(changed_path), "--screen-column", "cancellation_status", "--ontology", "proposed_v1"]) == 2
    assert "differs from the one this sample was drawn from" in capsys.readouterr().err


def test_the_sheet_command_works_on_a_frame_with_measurement_columns_and_blinds_them(tmp_path, monkeypatch):
    # the original defect: a frame carrying `mapped` made make_sheet refuse the whole sample ("columns a blinded reviewer must not see")
    frozen = _frozen_plan(tmp_path)
    frame_path, frame = _frame_file(tmp_path)
    assert {"mapped", "bail_type"} <= set(frame.columns)
    assert tool.main(["draw", str(frozen), "--frame", str(frame_path)]) == 0
    monkeypatch.setattr(tool, "excerpt", lambda path: "text")
    assert tool.main(["sheet", str(frozen)]) == 0
    sheet = pd.read_csv(frozen.parent / "sheet_blank.csv", dtype=str, keep_default_na=False)
    assert not ({"mapped", "cancellation_status", "court", "order_uid", "path"} & set(sheet.columns))
    assert (sheet["bail_type"] == "").all() and not sheet.apply(lambda col: col.str.contains("granted")).any().any()     # the reviewer's field is blank, the rule's value is absent


def _manifest_frame(tmp_path):
    from bail_auditor.awsdata.review_frame import build_review_frame
    f = pd.DataFrame([dict(cnr=f"c{i:03d}", court="Allahabad High Court" if i % 2 else "High Court of Kerala", bench="b", year=2021,
                           decided=pd.Timestamp("2021-03-01") + pd.Timedelta(days=i), mapped="granted", bail_type="regular", sections="IPC:302",
                           cancellation_status="false" if i % 5 else "unknown", cancellation_basis="heading_no_cue", extraction_status="parsed") for i in range(30)])
    frame, manifest = build_review_frame(f, source_label="synthetic")
    frame = frame.assign(path="p/" + frame["order_uid"] + ".pdf", document_ref="ref/" + frame["order_uid"])
    frame_path, manifest_path = tmp_path / "frame_v2.parquet", tmp_path / "manifest.json"
    frame.to_parquet(frame_path, index=False)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return frame, frame_path, manifest_path


def test_the_frame_is_re_verified_with_its_manifest_at_scoring_time(tmp_path, monkeypatch, capsys):
    frame, frame_path, manifest_path = _manifest_frame(tmp_path)
    frozen = _frozen_plan(tmp_path, strata_columns=["court", "cancellation_status"])
    assert tool.main(["draw", str(frozen), "--frame", str(frame_path), "--frame-manifest", str(manifest_path)]) == 0
    monkeypatch.setattr(tool, "excerpt", lambda path: "text")
    assert tool.main(["sheet", str(frozen)]) == 0 and tool.main(["ledger", str(frozen)]) == 0
    run = frozen.parent
    sheet = pd.read_csv(run / "sheet_blank.csv", dtype=str, keep_default_na=False)
    sheet.loc[:, ["proceeding_type", "multiple_or_partial_result", "reviewer_id", "reviewer_kind", "reviewed_on", "full_document_used"]] = [
        "bail_application_regular", "no", "R1", "human", "2026-12-02", "yes"]
    done = run / "sheet_R1.csv"
    sheet.to_csv(done, index=False)
    score = ["score", str(done), "--frame", str(frame_path), "--screen-column", "cancellation_status", "--ontology", "proposed_v1"]
    capsys.readouterr()
    assert tool.main(score + ["--frame-manifest", str(manifest_path)]) == 0
    assert tool.main(score) == 2                                                                      # the draw named a manifest: it must be supplied
    assert "supply it" in capsys.readouterr().err
    # a flipped membership flag with every order id, stratum and measurement unchanged
    flipped = frame.copy()
    flipped.loc[flipped.index[4], "in_headline"] = not flipped["in_headline"].iloc[4]
    flipped_path = tmp_path / "flipped.parquet"
    flipped.to_parquet(flipped_path, index=False)
    assert tool.main(["score", str(done), "--frame", str(flipped_path), "--screen-column", "in_headline", "--ontology", "proposed_v1",
                      "--frame-manifest", str(manifest_path)]) == 2
    assert "differs from the one this sample was drawn from" in capsys.readouterr().err
    # an edited manifest is refused even with the right frame
    edited = json.loads(manifest_path.read_text(encoding="utf-8"))
    edited["membership_counts"] = {"in_headline": 1, "source_population_only": 29}
    edited_path = tmp_path / "edited_manifest.json"
    edited_path.write_text(json.dumps(edited), encoding="utf-8")
    assert tool.main(score + ["--frame-manifest", str(edited_path)]) == 2
    # a reference column that was not bound at draw time is refused
    assert tool.main(["score", str(done), "--frame", str(frame_path), "--field", "proceeding_type", "--reference-column", "path",
                      "--frame-manifest", str(manifest_path)]) == 2
    assert "not a bound column" in capsys.readouterr().err


def test_a_sheet_from_another_draw_is_refused_by_the_score_command(tmp_path, monkeypatch):
    frame_path, _ = _frame_file(tmp_path)
    paths = {}
    for name, seed in (("a", 111), ("b", 222)):
        frozen = _frozen_plan(tmp_path, name, seed=seed)
        assert tool.main(["draw", str(frozen), "--frame", str(frame_path)]) == 0
        monkeypatch.setattr(tool, "excerpt", lambda path: "text")
        assert tool.main(["sheet", str(frozen)]) == 0
        assert tool.main(["ledger", str(frozen)]) == 0
        sheet = pd.read_csv(frozen.parent / "sheet_blank.csv", dtype=str, keep_default_na=False)
        sheet.loc[:, ["proceeding_type", "multiple_or_partial_result", "reviewer_id", "reviewer_kind", "reviewed_on", "full_document_used"]] = ["bail_application_regular", "no", "R1", "human", "2026-12-02", "yes"]
        sheet.to_csv(frozen.parent / "sheet_R1.csv", index=False)
        paths[name] = frozen.parent
    # sheet of draw b with the key, ledger and report of draw a
    assert tool.main(["score", str(paths["b"] / "sheet_R1.csv"), "--frame", str(frame_path), "--screen-column", "cancellation_status", "--ontology", "proposed_v1",
                      "--key", str(paths["a"] / "key.csv"), "--ledger", str(paths["a"] / "ledger.json"), "--report", str(paths["a"] / "sample_report.json")]) == 2
    assert tool.main(["score", str(paths["a"] / "sheet_R1.csv"), "--frame", str(frame_path), "--screen-column", "cancellation_status", "--ontology", "proposed_v1"]) == 0


def test_the_ai_diagnostic_mode_accepts_a_model_sheet_but_never_claims_a_human_gate(tmp_path, monkeypatch, capsys):
    frozen = _frozen_plan(tmp_path)
    frame_path, _ = _frame_file(tmp_path)
    assert tool.main(["draw", str(frozen), "--frame", str(frame_path)]) == 0
    monkeypatch.setattr(tool, "excerpt", lambda path: "text")
    assert tool.main(["sheet", str(frozen)]) == 0 and tool.main(["ledger", str(frozen)]) == 0
    run = frozen.parent
    sheet = pd.read_csv(run / "sheet_blank.csv", dtype=str, keep_default_na=False)
    ledger = json.loads((run / "ledger.json").read_text())
    key = pd.read_csv(run / "key.csv", dtype=str, keep_default_na=False)
    live = sheet["item_id"].isin(key[key["order_uid"].isin(ledger["active"])]["item_id"])
    sheet.loc[live, ["proceeding_type", "reviewer_id", "reviewer_kind", "reviewed_on", "full_document_used"]] = ["bail_cancellation", "model-x", "model", "2026-12-02", "yes"]
    path = run / "sheet_AI.csv"
    sheet.to_csv(path, index=False)
    assert tool.main(["score", str(path), "--frame", str(frame_path), "--screen-column", "cancellation_status", "--ontology", "proposed_v1"]) == 2   # human mode refuses it
    capsys.readouterr()
    assert tool.main(["score", str(path), "--frame", str(frame_path), "--mode", "ai-diagnostic"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["human_gate_satisfied"] is False and out["population_claim"] is None and out["reviewer_kinds"] == {"model": len(ledger["active"])}
