"""Unit tests for the pure ranking function (no app, no DB)."""

from app.matching import rank_by_similarity


def test_ranks_identical_vector_first():
    query = [1.0, 0.0]
    candidates = [[0.0, 1.0], [1.0, 0.0], [0.7, 0.7]]

    ranked = rank_by_similarity(query, candidates)

    assert ranked[0][0] == 1  # identical direction wins
    assert ranked[0][1] == 1.0
    assert ranked[-1][0] == 0  # orthogonal vector last
    assert abs(ranked[-1][1]) < 1e-6


def test_handles_unnormalized_input():
    # Same direction, different magnitude => still a perfect match.
    ranked = rank_by_similarity([2.0, 0.0], [[10.0, 0.0]])
    assert ranked == [(0, 1.0)]


def test_empty_candidate_list():
    assert rank_by_similarity([1.0, 0.0], []) == []


def test_zero_vector_does_not_crash():
    ranked = rank_by_similarity([1.0, 0.0], [[0.0, 0.0], [1.0, 0.0]])
    assert ranked[0] == (1, 1.0)
