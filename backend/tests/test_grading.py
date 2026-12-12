from __future__ import annotations

import pytest

from core.grading import grade_answer

CHOICE = {
    "type": "choice",
    "answer": "B",
    "options": ["A. 队列", "B. 栈", "C. 线性表", "D. 二叉树"],
}


@pytest.mark.parametrize(
    "response, expected",
    [
        ("B", "correct"),
        ("b", "correct"),
        ("B. 栈", "correct"),
        ("栈", "correct"),
        ("A", "incorrect"),
        ("", "incorrect"),
    ],
)
def test_grade_choice(response, expected):
    result, method = grade_answer(CHOICE, response)
    assert (result, method) == (expected, "auto")


def test_grade_fill_normalizes_fullwidth_and_symbols():
    question = {"type": "fill", "answer": "O(n²)"}
    assert grade_answer(question, "O(n^2)")[0] == "correct"
    assert grade_answer(question, " Ｏ（ｎ²） ")[0] == "correct"


def test_grade_fill_accepts_alternatives():
    question = {"type": "fill", "answer": "栈 / 堆栈"}
    assert grade_answer(question, "堆栈")[0] == "correct"
    assert grade_answer(question, "队列")[0] == "incorrect"


def test_subjective_requires_self_result():
    with pytest.raises(ValueError):
        grade_answer({"type": "short", "answer": "要点"}, "我的回答")
    assert grade_answer(
        {"type": "short", "answer": "要点"}, "我的回答", self_result="correct"
    ) == ("correct", "self")
