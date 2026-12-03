import json
import sys
from pathlib import Path

import pytest

ROOT =Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_dashboard_data  # noqa: E402


from bail_auditor.dashboard import active as A  # noqa: E402


def active_json(out, key):
    """The named file of the active release, verified against the hash the active record holds."""
    return A.load_active_json(out, key)


def args(inputs, out):
    # Partial profile, and the features tables pointed at files that do not exist, so these tests exercise the bundle and
    # not the generation checks (those have their own tests below and in test_release.py).
    none = out.parent / "none.parquet"
    return ["--artifacts", str(inputs["phase3"]), "--external", str(inputs["ibps"]),
            "--decision", str(inputs["decision"]), "--unified", str(inputs["csv"]), "--profile", "partial", "--no-larger", "--no-orders",
            "--no-similar", "--similar-features-b", str(none), "--similar-features-a", str(none), "--larger-wider-features", str(none),
            "--orders-features", str(none), "--larger-ladder-assessment", str(none), "--proceeding-status", str(none), "--larger-unknown-std", str(none), "--larger-status-summary", str(none), "--out", str(out)]


def test_cli_writes_bundle_and_manifest(inputs, tmp_path, capsys):
    out = tmp_path / "out"
    assert build_dashboard_data.main(args(inputs, out)) == 0
    assert sorted(p.name for p in out.iterdir()) == ["active.json", "releases"] and A.verify_active(out) == []
    assert sorted(p.name for p in A.release_dir(out).iterdir()) == ["bundle.json", "manifest.json"]
    summary = json.loads(capsys.readouterr().out)
    assert summary["lookup_cells"] > 0 and len(summary["build_id"]) == 16


def test_cli_refuses_and_writes_nothing_when_an_artifact_is_tampered(inputs, tmp_path, capsys):
    path = inputs["phase3"] / "group_overview.csv"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    out = tmp_path / "out"
    assert build_dashboard_data.main(args(inputs, out)) == 2
    assert "REFUSED" in capsys.readouterr().err and not out.exists()


def test_cli_turns_a_missing_input_into_a_refusal(inputs, tmp_path, capsys):
    argv = args(inputs, tmp_path / "out")
    argv[argv.index("--decision") + 1] = str(tmp_path / "nope.json")
    assert build_dashboard_data.main(argv) == 2 and "REFUSED" in capsys.readouterr().err


def test_cli_includes_the_larger_data_section_when_both_files_are_given(inputs, tmp_path, capsys):
    from test_larger import write

    standardized, ladder = write(tmp_path)
    out = tmp_path / "out"
    argv = [a for a in args(inputs, out) if a != "--no-larger"] + [
        "--larger-standardized", str(standardized), "--larger-ladder", str(ladder)]
    assert build_dashboard_data.main(argv) == 0
    assert json.loads(capsys.readouterr().out)["larger_data"] is True
    assert active_json(out, "bundle")["larger"]["courts"][0]["name"] == "Alpha"


def test_cli_refuses_a_malformed_larger_result(inputs, tmp_path, capsys):
    from test_larger import write

    bad = json.loads(json.dumps({"table": [], "support": {"strata_total": 1, "strata_used": 1}, "spread": {"point": 0, "ci_low": 0, "ci_high": 0}, "n_eligible": 0}))
    standardized, ladder = write(tmp_path, standardized=bad)
    out = tmp_path / "out"
    argv = [a for a in args(inputs, out) if a != "--no-larger"] + [
        "--larger-standardized", str(standardized), "--larger-ladder", str(ladder)]
    assert build_dashboard_data.main(argv) == 2 and not out.exists()


def test_cli_writes_orders_json_when_the_inputs_exist(inputs, tmp_path, capsys):
    from test_orders import _features, _links

    feats = _features([dict(cnr="ZZHC0000000020", court="Orissa High Court", mapped="granted", bail_type="regular", sections="IPC:302;IPC:34")])
    feats_path, links_path = tmp_path / "features.parquet", tmp_path / "links.parquet"
    feats.to_parquet(feats_path)
    _links(feats).to_parquet(links_path)
    out = tmp_path / "out"
    argv = [a for a in args(inputs, out) if a != "--no-orders"] + ["--orders-features", str(feats_path), "--orders-links", str(links_path)]
    assert build_dashboard_data.main(argv) == 0
    assert json.loads(capsys.readouterr().out)["orders"] == 1
    assert sorted(p.name for p in A.release_dir(out).iterdir()) == ["bundle.json", "manifest.json", "orders.json"] and A.verify_active(out) == []


def test_cli_adds_the_sensitivity_run_when_given(inputs, tmp_path, capsys):
    from test_larger import CLUSTERED, STRICT, write

    standardized, ladder = write(tmp_path, CLUSTERED)
    strict = tmp_path / "strict.json"
    strict.write_text(json.dumps(STRICT), encoding="utf-8")
    out = tmp_path / "out"
    argv = [a for a in args(inputs, out) if a != "--no-larger"] + [
        "--larger-standardized", str(standardized), "--larger-ladder", str(ladder), "--larger-sensitivity", str(strict)]
    assert build_dashboard_data.main(argv) == 0
    bundle = active_json(out, "bundle")
    assert bundle["larger"]["sensitivity"]["spread"]["point"] == 0.29
    assert "larger/sensitivity.json" in bundle["meta"]["sources"]


def test_cli_adds_the_selection_check_when_given(inputs, tmp_path, capsys):
    from test_larger import CLUSTERED, write, write_selection

    standardized, ladder = write(tmp_path, CLUSTERED)
    selection = write_selection(tmp_path)
    out = tmp_path / "out"
    argv = [a for a in args(inputs, out) if a != "--no-larger"] + [
        "--larger-standardized", str(standardized), "--larger-ladder", str(ladder),
        "--larger-sensitivity", str(tmp_path / "none.json"), "--larger-wider", str(tmp_path / "none.json"),
        "--larger-selection", str(selection)]
    assert build_dashboard_data.main(argv) == 0
    bundle = active_json(out, "bundle")
    assert bundle["larger"]["selection"]["spread"]["corrected"] == pytest.approx(0.18)
    assert "larger/selection.json" in bundle["meta"]["sources"]


def test_the_current_profile_refuses_to_leave_a_section_out(inputs, tmp_path, capsys):
    out = tmp_path / "out"
    argv = [a for a in args(inputs, out) if a != "partial"]
    argv[argv.index("--profile") + 1] = "current"
    assert build_dashboard_data.main(argv) == 2
    err = capsys.readouterr().err
    assert "REFUSED" in err and "not allowed in the current profile" in err and not out.exists()


def test_the_current_profile_refuses_when_a_required_input_is_missing(inputs, tmp_path, capsys):
    out = tmp_path / "out"
    argv = [a for a in args(inputs, out) if a not in ("--no-larger", "--no-orders", "--no-similar")]
    argv[argv.index("--profile") + 1] = "current"
    assert build_dashboard_data.main(argv) == 2
    err = capsys.readouterr().err
    assert "required inputs are missing" in err and "none.parquet" in err and "ladder validity assessment" in err and not out.exists()


def test_a_partial_build_says_what_it_leaves_out_in_the_bundle_and_manifest(inputs, tmp_path, capsys):
    out = tmp_path / "out"
    assert build_dashboard_data.main(args(inputs, out)) == 0
    bundle = active_json(out, "bundle")
    manifest = active_json(out, "manifest")
    release = bundle["meta"]["release"]
    assert release["profile"] == "partial" and release["omitted"] == ["cases like this", "larger data", "precedent orders"]
    assert release["generation"] == "parser2+status1" and len(release["id"]) == 16
    assert manifest["release_id"] == release["id"] and manifest["profile"] == "partial"


def test_a_comparison_that_does_not_match_its_features_table_is_refused(inputs, tmp_path, capsys):
    from test_larger import write
    from test_release import features, std_from
    from test_similar import BASE

    table = features()
    table_path = tmp_path / "features_b.parquet"
    table.to_parquet(table_path)
    stale = std_from(features(BASE + [("Kerala", "IPC:420", "regular", 5, 3, False)]))      # a different cohort
    standardized, ladder = write(tmp_path, standardized={**stale, "support": {"strata_total": 1, "strata_used": 1}, "spread": {"point": 0.109, "ci_low": 0.1, "ci_high": 0.12}})
    out = tmp_path / "out"
    argv = [a for a in args(inputs, out) if a not in ("--no-larger",)] + [
        "--larger-standardized", str(standardized), "--larger-ladder", str(ladder)]
    argv[argv.index("--similar-features-b") + 1] = str(table_path)
    assert build_dashboard_data.main(argv) == 2
    err = capsys.readouterr().err
    assert "do not belong to one current generation" in err and not out.exists()


def test_orders_built_from_a_table_that_was_not_reread_are_refused(inputs, tmp_path, capsys):
    from test_release import features

    table = features()
    features_path, orders_path = tmp_path / "features_b.parquet", tmp_path / "orders_features.parquet"
    table.to_parquet(features_path)
    table.to_parquet(orders_path)                                    # no sections_old column: never reread
    out = tmp_path / "out"
    argv = [a for a in args(inputs, out) if a not in ("--no-orders",)]
    argv[argv.index("--similar-features-b") + 1] = str(features_path)
    argv[argv.index("--orders-features") + 1] = str(orders_path)
    assert build_dashboard_data.main(argv) == 2
    assert "sections_old" in capsys.readouterr().err


def test_a_ladder_assessment_written_for_a_different_result_is_refused(inputs, tmp_path, capsys):
    import json

    from test_ladder_gates import assessment
    from test_larger import write

    standardized, ladder = write(tmp_path)
    other = tmp_path / "other_ladder.json"
    other.write_text(json.dumps({"bar_met": True, "different": 1}), encoding="utf-8")
    wrong = assessment(tmp_path, other)                       # names a different file by hash
    out = tmp_path / "out"
    argv = [a for a in args(inputs, out) if a != "--no-larger"] + ["--larger-standardized", str(standardized), "--larger-ladder", str(ladder)]
    argv[argv.index("--larger-ladder-assessment") + 1] = str(wrong)
    assert build_dashboard_data.main(argv) == 2
    assert "different version" in capsys.readouterr().err and not out.exists()


def test_a_ladder_without_an_assessment_is_built_but_carries_no_claim(inputs, tmp_path, capsys):
    from test_larger import write

    standardized, ladder = write(tmp_path)
    out = tmp_path / "out"
    argv = [a for a in args(inputs, out) if a != "--no-larger"] + ["--larger-standardized", str(standardized), "--larger-ladder", str(ladder)]
    assert build_dashboard_data.main(argv) == 0
    bundle = active_json(out, "bundle")
    gates = bundle["larger"]["ladder"]
    assert gates["numerical_gate"] is True and gates["data_validity_gate"] is None and gates["claim_allowed"] is False
    assert "larger data: ladder validity assessment" in bundle["meta"]["release"]["omitted"]
