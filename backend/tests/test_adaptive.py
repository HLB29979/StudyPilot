from __future__ import annotations

from core.adaptive import allocate_questions, weak_point_ids


def test_allocation_sums_to_requested_count():
    allocation = allocate_questions(7, ["a", "b", "c"], {})
    assert sum(allocation.values()) == 7


def test_weak_points_get_at_least_one():
    levels = {"a": "mastered", "b": "unmastered", "c": "fuzzy"}
    allocation = allocate_questions(4, ["a", "b", "c"], levels)
    assert allocation["b"] >= 1
    assert allocation["c"] >= 1
    assert sum(allocation.values()) == 4


def test_unmastered_gets_more_than_mastered():
    levels = {"a": "mastered", "b": "unmastered"}
    allocation = allocate_questions(6, ["a", "b"], levels)
    assert allocation["b"] > allocation["a"]


def test_small_budget_prioritizes_unmastered():
    levels = {"a": "mastered", "b": "fuzzy", "c": "unmastered"}
    allocation = allocate_questions(1, ["a", "b", "c"], levels)
    assert allocation == {"c": 1}


def test_weak_point_order():
    levels = {"a": "fuzzy", "b": "unmastered", "c": "mastered"}
    assert weak_point_ids(["a", "b", "c"], levels) == ["b", "a"]


def test_zero_count_returns_empty():
    assert allocate_questions(0, ["a"], {}) == {}
