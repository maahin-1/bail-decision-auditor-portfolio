import json
from pathlib import Path

import pandas as pd
import pytest

from bail_auditor.dashboard import bundle as B
from bail_auditor.dashboard.similar import SimilarError, build_similar, check_similar, court_totals

ROOT = Path(__file__).resolve().parents[2]
STANDARDIZED = {"table": [{"court": c, "crude_rate": 0.8, "labelled_share": 0.8}
                          for c in ("Allahabad", "Jharkhand", "Kerala", "Uttarakhand")], "caveats": ["Post hoc."]}
GAP = {"variants": [{"id": "1", "gap_points": 12.1}, {"id": "7", "gap_points": 25.4}, {"id": "2", "gap_points": 8.6}]}
FULL = {"Allahabad": "Allahabad High Court", "Jharkhand": "High Court of Jharkhand", "Kerala": "High Court of Kerala",
        "Uttarakhand": "High Court of Uttarakhand"}


def make(rows):
    """rows: (court, sections, bail_type, n, granted, rule_recovered). One features table."""
    out, i = [], 0
    for court, sections, bail, n, granted, rule in rows:
        for k in range(n):
            i += 1
            out.append(dict(cnr=f"X{i:06d}", court=FULL[court], bench="b", year=2022, decided=pd.Timestamp("2022-05-17"),
                            mapped="granted" if k < granted else "denied", bail_type=bail, sections=sections,
                            rule_recovered=rule, cancellation_status="false"))
    return pd.DataFrame(out)


BASE = [("Allahabad", "IPC:302", "regular", 50, 40, False),
        ("Allahabad", "IPC:302", "anticipatory", 40, 30, False),
        ("Jharkhand", "IPC:420", "regular", 60, 54, False),
        ("Kerala", "IPC:420", "regular", 35, 28, False),
        ("Uttarakhand", "NDPS:20", "regular", 31, 20, False)]


def pad(rows):
    """The builder expects all four courts; add a tiny filler for any that a test leaves out."""
    present = {r[0] for r in rows}
    return rows + [(c, "IPC:379", "regular", 2, 1, False) for c in FULL if c not in present]


def view(rows=BASE, strict=None, **kw):
    rows = pad(rows)
    strict = pad(strict) if strict is not None else rows
    return build_similar(make(rows), make(strict), STANDARDIZED, GAP, **kw)


def test_cells_under_the_minimum_are_absent_and_either_is_the_sum():
    doc = view(BASE + [("Allahabad", "IPC:420", "regular", 29, 20, False)])
    keys = set(doc["cells"])
    assert "Allahabad|Murder|Regular" in keys and "Allahabad|Murder|Anticipatory" in keys
    assert not any("Fraud or Cheating" in k and k.startswith("Allahabad") for k in keys)          # 29 orders: withheld
    both = doc["cells"]["Allahabad|Murder|*"]
    reg, ant = doc["cells"]["Allahabad|Murder|Regular"], doc["cells"]["Allahabad|Murder|Anticipatory"]
    assert both["n"] == reg["n"] + ant["n"] == 90 and both["grants"] == reg["grants"] + ant["grants"] == 70
    assert 0 <= both["low"] <= both["grants"] / both["n"] <= both["high"] <= 1
    assert check_similar(doc) == []


def test_either_is_withheld_when_one_part_is_small_so_the_small_part_cannot_be_subtracted():
    doc = view([("Kerala", "IPC:302", "regular", 80, 60, False), ("Kerala", "IPC:302", "anticipatory", 12, 5, False)])
    keys = set(doc["cells"])
    assert "Kerala|Murder|Regular" in keys                    # 80 orders: shown
    assert "Kerala|Murder|Anticipatory" not in keys           # 12 orders: absent
    assert "Kerala|Murder|*" not in keys                      # would give 12 by subtraction


def test_court_totals_are_not_published_because_they_would_give_a_withheld_group_by_subtraction():
    doc = view(BASE + [("Kerala", "IPC:383", "regular", 18, 15, False)])          # a small group of 18 in Kerala
    assert all(set(c) == {"name", "labelled_share"} for c in doc["courts"])
    assert not any("Extortion" in k and k.startswith("Kerala") for k in doc["cells"])
    assert court_totals(make(pad(BASE + [("Kerala", "IPC:383", "regular", 18, 15, False)])))["Kerala"] == (53, 43)


def test_strict_figures_follow_the_same_rule_on_the_parts_and_on_either():
    main = BASE + [("Kerala", "IPC:302", "regular", 100, 80, False), ("Kerala", "IPC:302", "anticipatory", 60, 50, False)]
    strict = BASE + [("Kerala", "IPC:302", "regular", 50, 45, False), ("Kerala", "IPC:302", "anticipatory", 60, 50, False)]
    doc = view(main, strict)
    cells = doc["cells"]
    assert cells["Kerala|Murder|Regular"]["strict"] == {"n": 50, "grants": 45}
    assert "strict" not in cells["Kerala|Murder|Anticipatory"]                              # equal to its main figure
    assert cells["Kerala|Murder|*"]["strict"] == {"n": 110, "grants": 95}
    assert "strict" not in cells["Allahabad|Murder|Regular"]
    small = view(main, BASE + [("Kerala", "IPC:302", "regular", 20, 18, False), ("Kerala", "IPC:302", "anticipatory", 60, 50, False)])
    assert small["cells"]["Kerala|Murder|Regular"]["strict_small"] is True and "strict" not in small["cells"]["Kerala|Murder|Regular"]
    # Either must not carry a figure: with the Anticipatory part ("same") it would give the small Regular part by subtraction.
    assert small["cells"]["Kerala|Murder|*"].get("strict_small") is True and "strict" not in small["cells"]["Kerala|Murder|*"]
    assert check_similar(doc) == [] and check_similar(small) == []


def test_recorded_only_follows_the_same_rule():
    rows = [("Jharkhand", "IPC:302", "regular", 40, 30, False), ("Jharkhand", "IPC:302", "regular", 50, 50, True),
            ("Jharkhand", "IPC:302", "anticipatory", 60, 40, False)]
    cells = view(rows)["cells"]
    assert cells["Jharkhand|Murder|Regular"]["rule_n"] == 50 and cells["Jharkhand|Murder|Regular"]["recorded_only"] == {"n": 40, "grants": 30}
    assert "recorded_only" not in cells["Jharkhand|Murder|Anticipatory"] and "recorded_small" not in cells["Jharkhand|Murder|Anticipatory"]
    assert cells["Jharkhand|Murder|*"]["recorded_only"] == {"n": 100, "grants": 70}
    few = view([("Jharkhand", "IPC:302", "regular", 90, 70, False), ("Jharkhand", "IPC:302", "regular", 5, 5, True),
                ("Jharkhand", "IPC:302", "anticipatory", 60, 40, False)])["cells"]
    assert few["Jharkhand|Murder|Regular"]["recorded_small"] is True and "rule_n" not in few["Jharkhand|Murder|Regular"]
    assert few["Jharkhand|Murder|*"].get("recorded_small") is True and "recorded_only" not in few["Jharkhand|Murder|*"]


def test_courts_carry_labelled_share_years_and_the_rule_sample_and_no_case_fields():
    doc = view()
    assert [c["name"] for c in doc["courts"]] == ["Allahabad", "Jharkhand", "Kerala", "Uttarakhand"]
    assert doc["gap"] == {"low": 8.6, "high": 25.4, "main": 12.1}
    assert doc["years"] == [2022, 2022] and doc["rule_sample"] == {"n": 150, "granted": 150}
    text = json.dumps(doc)
    assert "X0000" not in text and "cnr" not in text and "bench" not in text


def test_an_unlisted_court_or_a_missing_column_is_refused():
    odd = make(BASE)
    odd.loc[0, "court"] = "Orissa High Court"
    with pytest.raises(SimilarError):
        build_similar(odd, odd, STANDARDIZED, GAP)
    with pytest.raises(SimilarError):
        build_similar(make(BASE).drop(columns=["rule_recovered"]), make(BASE), STANDARDIZED, GAP)


@pytest.mark.parametrize("mutate", [
    lambda d: d["cells"]["Allahabad|Murder|*"].update(n=3, grants=2),
    lambda d: d["cells"]["Allahabad|Murder|*"].update(grants=999),
    lambda d: d["cells"]["Allahabad|Murder|*"].update(cnr="X"),
    lambda d: d["cells"].update({"Orissa|Murder|*": dict(d["cells"]["Allahabad|Murder|*"])}),
    lambda d: d["cells"].pop("Allahabad|Murder|Anticipatory"),                                  # Either without a part
    lambda d: d["cells"]["Allahabad|Murder|*"].update(n=91),                                    # not the sum
    lambda d: d["courts"][0].update(n=6543),                                                    # a court total
])
def test_the_check_stops_a_tampered_section(mutate):
    doc = view()
    mutate(doc)
    assert check_similar(doc)


def test_bundle_carries_and_hashes_the_section(inputs, tmp_path):
    doc = view()
    sources = {"features_b": tmp_path / "b.txt"}
    sources["features_b"].write_text("b", encoding="utf-8")
    full = B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"], similar=(doc, sources))
    assert full["similar"]["min_cell"] == 30 and "similar/features_b" in full["meta"]["sources"]
    assert B.build_bundle(inputs["phase3"], inputs["ibps"], inputs["decision"], inputs["csv"])["similar"] is None


# Drift and attack tests against the saved four-court artifacts.
ARTIFACTS = ROOT / "artifacts" / "awsdata"
PARQUET_B = ARTIFACTS / "features_v2_validated4_parser2_status1_ruleB.parquet"
PARQUET_A = ARTIFACTS / "features_v2_validated4_parser2_status1_ruleA.parquet"
SAVED = ARTIFACTS / "standardized_v2_validated4_parser2_status1_ruleB" / "standardized.json"
needs = pytest.mark.skipif(not (PARQUET_B.exists() and PARQUET_A.exists() and SAVED.exists()), reason="saved artifacts not present")


@needs
def test_court_totals_computed_from_the_data_match_the_saved_four_court_table():
    saved = json.loads(SAVED.read_text(encoding="utf-8"))
    totals = court_totals(pd.read_parquet(PARQUET_B))
    assert sum(n for n, _ in totals.values()) == saved["n_eligible"] == saved["population"]["eligible"]   # the count comes from the saved result, not a constant
    for row in saved["table"]:
        n, grants = totals[row["court"]]
        assert n == row["n"] and grants / n == pytest.approx(row["crude_rate"], abs=1e-9)


@needs
def test_no_subtraction_of_published_figures_gives_a_group_under_the_minimum():
    saved = json.loads(SAVED.read_text(encoding="utf-8"))
    doc = build_similar(pd.read_parquet(PARQUET_B), pd.read_parquet(PARQUET_A), saved)
    assert check_similar(doc) == [] and all(v["n"] >= 30 for v in doc["cells"].values())
    cells, sep = doc["cells"], doc["separator"]
    for key, cell in cells.items():
        court, category, bail = key.split(sep)
        if bail != "*":
            continue
        kids = [cells[sep.join((court, category, b))] for b in doc["bail_types"]]
        for i, kid in enumerate(kids):
            other = kids[1 - i]
            implied_n = cell["n"] - other["n"]
            assert implied_n == kid["n"] and implied_n >= 30
            if "strict" in cell:                       # the strict part of a child is whatever is published or equal to main
                assert "strict_small" not in kid
                other_strict = other.get("strict") or {"n": other["n"], "grants": other["grants"]}
                assert cell["strict"]["n"] - other_strict["n"] >= 30
            if "recorded_only" in cell:
                assert "recorded_small" not in kid
                other_rec = other.get("recorded_only") or {"n": other["n"], "grants": other["grants"]}
                assert cell["recorded_only"]["n"] - other_rec["n"] >= 30
                assert cell["rule_n"] - other.get("rule_n", 0) in (0,) or cell["rule_n"] - other.get("rule_n", 0) >= 30
    published = sum(1 for k in cells if k.endswith("|*"))
    assert published > 20                               # the rule withholds some cells but leaves most of them
