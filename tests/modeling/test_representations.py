import dataclasses
import math

import numpy as np
import pytest

from bail_auditor.modeling.representations import (
    RepresentationConfig,
    identical_text_groups,
    neighbour_section_lift,
    representation_text,
    select_representation,
    tfidf_svd_representation,
)

CFG = RepresentationConfig()


def test_config_defaults_are_the_preregistered_values():
    assert CFG.min_section_lift == 2.0
    assert CFG.prefer_base_margin == 0.1
    assert CFG.k_neighbours == 10
    assert CFG.svd_components == 256


def test_representation_text_masks_outcome_wording_and_sections():
    text = representation_text("Under Section 302 IPC the accused sought bail. Bail was granted.")
    assert "302" not in text and "IPC" not in text
    assert "granted" not in text.lower()
    assert "accused sought" in text


def test_identical_text_groups_ignore_case_and_whitespace_and_row_order():
    a = identical_text_groups(["Same  facts.", "other", "same facts."])
    assert a[0] == a[2] and a[0] != a[1]
    b = identical_text_groups(["other", "same facts.", "Same  facts."])
    # ids are a pure function of the text, not of row order
    assert {"other": b[0], "same": b[1]} == {"other": a[1], "same": a[0]}
    assert b[1] == b[2]


def test_tfidf_svd_shape_dtype_and_determinism():
    texts = [f"theft of goods case {i % 5} shop" for i in range(30)] + [
        f"murder weapon attack {i % 5} knife" for i in range(30)
    ]
    a = tfidf_svd_representation(texts, 8, seed=1)
    b = tfidf_svd_representation(texts, 8, seed=1)
    assert a.shape == (60, 8) and a.dtype == np.float32
    np.testing.assert_allclose(a, b)


def test_lift_of_perfectly_clustered_vectors():
    rng = np.random.default_rng(0)
    vectors = np.vstack(
        [rng.normal(0, 0.05, (20, 4)) + [1, 0, 0, 0], rng.normal(0, 0.05, (20, 4)) + [0, 1, 0, 0]]
    )
    sets = [frozenset({"302"})] * 20 + [frozenset({"420"})] * 20
    result = neighbour_section_lift(vectors, sets, np.arange(40), k=5)
    assert result["eligible"] == 40
    assert result["observed"] == pytest.approx(1.0)
    assert result["chance"] == pytest.approx(19 / 39)
    assert result["lift"] == pytest.approx(39 / 19)


def test_lift_of_random_vectors_is_about_one():
    rng = np.random.default_rng(1)
    vectors = rng.normal(size=(200, 16))
    sets = [frozenset({"302"}) if i % 2 else frozenset({"420"}) for i in range(200)]
    result = neighbour_section_lift(vectors, sets, np.arange(200), k=10)
    assert 0.8 <= result["lift"] <= 1.2


def test_identical_text_copies_are_never_each_others_neighbours():
    # 6 identical copies (one group, section A) far from 6 tight, distinct cases (section B).
    a_vec = np.tile([5.0, 0, 0, 0], (6, 1))
    rng = np.random.default_rng(2)
    b_vec = rng.normal(0, 0.01, (6, 4)) + [0, 1, 0, 0]
    vectors = np.vstack([a_vec, b_vec])
    sets = [frozenset({"A"})] * 6 + [frozenset({"B"})] * 6
    groups = np.array([0] * 6 + list(range(1, 7)))
    result = neighbour_section_lift(vectors, sets, groups, k=3)
    # A rows can only see B rows (0 hits); B rows see B rows (all hits) -> exactly 0.5
    assert result["observed"] == pytest.approx(0.5)


def test_cases_without_sections_are_ineligible():
    rng = np.random.default_rng(3)
    vectors = rng.normal(size=(30, 4))
    sets = [frozenset({"302"})] * 20 + [frozenset()] * 10
    result = neighbour_section_lift(vectors, sets, np.arange(30), k=3)
    assert result["eligible"] == 20


def test_too_few_eligible_cases_raises():
    with pytest.raises(ValueError, match="eligible"):
        neighbour_section_lift(np.zeros((3, 2)), [frozenset({"1"})] * 3, np.arange(3), k=10)


def test_selection_prefers_base_within_the_margin():
    assert select_representation({"base": 2.5, "tfidf_svd": 2.55}, CFG)["selected"] == "base"
    assert select_representation({"base": 2.5, "tfidf_svd": 2.6}, CFG)["selected"] == "base"


def test_selection_picks_tfidf_when_clearly_better():
    result = select_representation({"base": 2.2, "tfidf_svd": 3.0}, CFG)
    assert result["selected"] == "tfidf_svd"
    assert result["reason"]


def test_selection_only_considers_representations_that_reach_the_minimum():
    assert select_representation({"base": 1.4, "tfidf_svd": 2.1}, CFG)["selected"] == "tfidf_svd"
    assert select_representation({"base": 2.1, "tfidf_svd": 1.4}, CFG)["selected"] == "base"


def test_selection_is_none_when_neither_reaches_the_minimum():
    result = select_representation({"base": 1.5, "tfidf_svd": 1.9}, CFG)
    assert result["selected"] is None
    assert "minimum" in result["reason"]


def test_selection_fails_closed_on_non_finite_lifts():
    assert select_representation({"base": math.nan, "tfidf_svd": math.nan}, CFG)["selected"] is None
    assert select_representation({"base": math.nan, "tfidf_svd": 2.5}, CFG)["selected"] == "tfidf_svd"


def test_selection_threshold_boundary_passes_exactly_at_the_minimum():
    cfg = dataclasses.replace(CFG, min_section_lift=0.1 + 0.2)  # 0.30000000000000004
    assert select_representation({"base": 0.3, "tfidf_svd": 0.0}, cfg)["selected"] == "base"


def test_fewer_than_k_valid_candidates_uses_only_valid_neighbours():
    # 10 identical copies (group 0, section A) at angle 0 plus four distinct cases
    # at 90/95/100/105 degrees with sections A, A, B, B; k=5.
    angles = np.radians([90.0, 95.0, 100.0, 105.0])
    others = np.column_stack([np.cos(angles), np.sin(angles)])
    vectors = np.vstack([np.tile([1.0, 0.0], (10, 1)), others])
    sets = [frozenset({"A"})] * 10 + [frozenset({"A"}), frozenset({"A"}), frozenset({"B"}), frozenset({"B"})]
    groups = np.array([0] * 10 + [1, 2, 3, 4])
    result = neighbour_section_lift(vectors, sets, groups, k=5)
    # Copies have only 4 valid candidates (the others): hits = A, A -> 2/4 = 0.5 each.
    # Others have 5 neighbours: o1 and o2 (A) reach 3 hits of 5 (two A copies + the other A);
    # o3 and o4 (B) reach 1 of 5 (each other). observed = (10*0.5 + 0.6 + 0.6 + 0.2 + 0.2) / 14
    assert result["observed"] == pytest.approx(6.6 / 14)
    # chance: copies 2/4; o1, o2: 11/13 (ten A copies + the other A); o3, o4: 1/13.
    assert result["chance"] == pytest.approx((10 * 0.5 + 2 * 11 / 13 + 2 * 1 / 13) / 14)


def test_lift_rejects_mismatched_input_lengths():
    vectors = np.zeros((12, 2))
    sets = [frozenset({"A"})] * 12
    with pytest.raises(ValueError, match="same length"):
        neighbour_section_lift(vectors, sets[:11], np.arange(12), k=3)
    with pytest.raises(ValueError, match="same length"):
        neighbour_section_lift(vectors, sets, np.arange(11), k=3)
    with pytest.raises(ValueError, match="same length"):
        neighbour_section_lift(vectors[:11], sets, np.arange(12), k=3)


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_lift_rejects_non_finite_vectors_in_eligible_rows(bad):
    rng = np.random.default_rng(4)
    vectors = rng.normal(size=(12, 3))
    vectors[2, 1] = bad
    sets = [frozenset({"A"})] * 12
    with pytest.raises(ValueError, match="non-finite"):
        neighbour_section_lift(vectors, sets, np.arange(12), k=3)


def test_lift_ignores_non_finite_vectors_in_ineligible_rows():
    rng = np.random.default_rng(5)
    vectors = rng.normal(size=(14, 3))
    vectors[13, 0] = np.nan
    sets = [frozenset({"A"})] * 13 + [frozenset()]
    assert neighbour_section_lift(vectors, sets, np.arange(14), k=3)["eligible"] == 13


def test_single_group_returns_nan_without_warnings():
    import warnings

    rng = np.random.default_rng(6)
    vectors = rng.normal(size=(12, 3))
    sets = [frozenset({"A"})] * 12
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = neighbour_section_lift(vectors, sets, np.zeros(12, dtype=int), k=3)
    assert result["eligible"] == 12
    assert math.isnan(result["observed"])
    assert math.isnan(result["chance"])
    assert math.isnan(result["lift"])
