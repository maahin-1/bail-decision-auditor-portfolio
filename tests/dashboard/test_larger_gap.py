import json

import pytest

from bail_auditor.dashboard import bundle as B
from bail_auditor.dashboard.larger import LargerError, build_larger_view
from test_larger import write

VARIANTS = {"variants": [
    {"id": "1", "label": "published method", "rates": {"Alpha": 0.93, "Beta": 0.60}, "gap_points": 33.0, "order": ["Alpha", "Beta"],
     "highest": "Alpha", "lowest": "Beta", "strata_used": 10, "strata_total": 22, "same_order_as_main": True},
    {"id": "7", "label": "Beta on recorded outcomes only", "rates": {"Alpha": 0.93, "Beta": 0.50}, "gap_points": 43.0,
     "order": ["Alpha", "Beta"], "highest": "Alpha", "lowest": "Beta", "strata_used": 10, "strata_total": 22,
     "same_order_as_main": True},
]}


def _write_gap(tmp_path, doc=VARIANTS):
    p = tmp_path / "sensitivity.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def test_gap_variants_are_summarised_with_their_range(tmp_path):
    s, l = write(tmp_path)
    view = build_larger_view(s, l, gap_variants_path=_write_gap(tmp_path))
    gv = view["gap_variants"]
    assert gv["main_gap_points"] == 33.0 and gv["range"] == {"low": 33.0, "high": 43.0}
    assert [v["id"] for v in gv["variants"]] == ["1", "7"] and "depends on how it is adjusted" in gv["label"]
    assert build_larger_view(s, l)["gap_variants"] is None


@pytest.mark.parametrize("mutate", [
    lambda d: d["variants"][0].update(gap_points=140.0),
    lambda d: d["variants"][0]["rates"].update(Alpha=1.5),
    lambda d: d["variants"][1].pop("order"),
    lambda d: d["variants"].pop(0),
])
def test_malformed_gap_variants_are_refused(tmp_path, mutate):
    bad = json.loads(json.dumps(VARIANTS))
    mutate(bad)
    s, l = write(tmp_path)
    with pytest.raises(LargerError):
        build_larger_view(s, l, gap_variants_path=_write_gap(tmp_path, bad))


def _reread_inputs(tmp_path):
    res = {"ruleB": {"Kerala": {"category_before": 0.45, "category_after": 0.68, "gained": 1772},
                     "Alpha": {"category_before": 0.82, "category_after": 0.82, "gained": 2}}}
    paths = {"res": tmp_path / "res.json"}
    paths["res"].write_text(json.dumps(res), encoding="utf-8")
    for name, point in (("b0", 0.121), ("b1", 0.109), ("a0", 0.100), ("a1", 0.080)):
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps({"spread": {"point": point}}), encoding="utf-8")
    return (paths["res"], paths["b0"], paths["b1"], paths["a0"], paths["a1"]), res


def test_the_section_reader_fix_is_summarised_before_and_after(tmp_path):
    paths, _ = _reread_inputs(tmp_path)
    s, l = write(tmp_path)
    rr = build_larger_view(s, l, reread_paths=paths)["reread"]
    assert rr["gap"]["main_before"] == pytest.approx(12.1) and rr["gap"]["strict_after"] == pytest.approx(8.0)
    assert rr["coverage"][0]["name"] == "Kerala" and rr["coverage"][0]["gained"] == 1772 and rr["line_points"] == 2.0
    assert "once" in rr["label"] and "current one on every page" in rr["label"]


def test_a_malformed_reread_is_refused(tmp_path):
    paths, res = _reread_inputs(tmp_path)
    res["ruleB"]["Kerala"]["category_after"] = 1.4
    paths[0].write_text(json.dumps(res), encoding="utf-8")
    s, l = write(tmp_path)
    with pytest.raises(LargerError):
        build_larger_view(s, l, reread_paths=paths)


def test_bundle_hashes_the_gap_and_reread_files_when_given(inputs, tmp_path):
    s, l = write(tmp_path)
    paths, _ = _reread_inputs(tmp_path)
    larger = (s, l, None, None, None, _write_gap(tmp_path), paths)
    full = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"], larger=larger)
    assert {"larger/gap_variants.json", "larger/reread_resections.json", "larger/reread_before_b.json",
            "larger/reread_before_a.json"} <= set(full["meta"]["sources"])
