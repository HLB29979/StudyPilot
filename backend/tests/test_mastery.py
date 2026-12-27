from __future__ import annotations

import pytest

from core.mastery import AnswerRecord, compute_mastery


def records(*results: str) -> list[AnswerRecord]:
    return [
        AnswerRecord(result=result, answered_at=f"2026-01-01T00:00:{index:02d}+00:00")
        for index, result in enumerate(results, 1)
    ]


@pytest.mark.parametrize(
    "results, expected",
    [
        ((), "insufficient"),
        (("correct",), "insufficient"),
        (("incorrect",), "insufficient"),
        (("correct", "correct"), "mastered"),
        (("incorrect", "correct"), "fuzzy"),
        (("correct", "incorrect"), "fuzzy"),
        (("incorrect", "incorrect"), "unmastered"),
        (("incorrect", "correct", "correct"), "mastered"),
        (("incorrect", "incorrect", "correct"), "fuzzy"),
        (("correct", "incorrect", "incorrect"), "unmastered"),
        (("correct", "incorrect", "correct", "correct"), "mastered"),
    ],
)
def test_mastery_levels(results, expected):
    state = compute_mastery(records(*results))
    assert state.level == expected
    assert state.answer_count == len(results)
    if expected == "insufficient":
        assert state.label == "待评估"
        assert f"再完成 {2 - len(results)} 次" in state.rule


def test_mastery_evidence_counts():
    state = compute_mastery(records("incorrect", "correct", "correct"))
    assert state.correct_count == 2
    assert state.error_count == 1
    assert state.consecutive_correct == 2
    assert state.last_answered_at == "2026-01-01T00:00:03+00:00"
    assert state.label == "掌握"


def test_mastery_sorts_out_of_order_events():
    ordered = [
        AnswerRecord(result="incorrect", answered_at="2026-01-01T00:00:01+00:00"),
        AnswerRecord(result="correct", answered_at="2026-01-01T00:00:03+00:00"),
        AnswerRecord(result="correct", answered_at="2026-01-01T00:00:02+00:00"),
    ]
    assert compute_mastery(ordered).level == "mastered"


def test_mastery_rejects_invalid_result():
    with pytest.raises(ValueError):
        compute_mastery([AnswerRecord(result="maybe", answered_at="2026-01-01T00:00:00+00:00")])
