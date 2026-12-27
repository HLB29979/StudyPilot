"""模拟器首轮测试中出现的来源错位及单选题答案冲突。"""
import asyncio
import json

import pytest
from fastapi import HTTPException

from api import exercise, extract
from api.models import ExerciseRequest
from core.grading import checked_choice_key
from services.ingestion import ingest_material


def test_ingestion_checks_quote_against_original_segments(repo, monkeypatch):
    async def chat(**kw):
        text = kw["messages"][0]["content"]
        assert "【来源：第1段】\n栈与队列" in text
        assert "【来源：第3段】\n队列在队尾插入，在队头删除" in text
        return json.dumps({"knowledge_points": [
            {"id": "k1", "title": "队列先进先出", "description": "先入先出",
             "source": "第2段", "source_quote": "在队尾插入，在队头删除"},
            {"id": "k2", "title": "栈后进先出", "description": "后入先出",
             "source": "第1段", "source_quote": "栈的插入和删除都在栈顶"}
        ]})

    monkeypatch.setattr(extract, "chat", chat)
    course = repo.create_course("测试", "数据结构")
    text = "栈与队列\n\n栈的插入和删除都在栈顶。\n\n队列在队尾插入，在队头删除。"
    asyncio.run(ingest_material(repo, course["id"], "资料.txt", text.encode()))
    points = repo.list_knowledge(course["id"])["knowledge_points"]
    assert {p["title"]: [s["location_label"] for s in p["sources"]] for p in points} == {
        "队列先进先出": ["第3段"], "栈后进先出": ["第2段"]
    }


@pytest.mark.parametrize("explanation,expected", [
    ("所以正确答案是A。选项A正确。答案：A。", None),
    ("正确答案应为 A。答案：B。", None),
    ("A错误，故选Ｂ。", "B"),
    ("答案：B。", "B"),
    ("答案：C。", None),
])
def test_conclusion(explanation, expected):
    assert checked_choice_key("B", ["甲", "乙"], explanation) == expected


@pytest.mark.parametrize("repaired", [True, False])
def test_replace_conflicted_question_once(monkeypatch, repaired):
    req = ExerciseRequest(subject="队列", knowledge_points=[{"id": "p", "title": "队列"}],
                          types=["choice"], count=1)
    calls = []
    async def chat(**kw):
        if kw["system_prompt"] == exercise.REVIEW_PROMPT:
            return json.dumps({"0": [True, False, False, False]})
        calls.append(kw)
        retry = len(calls) == 2
        return json.dumps({"questions": [{
            "id": "0" if retry else "q1", "knowledge_point_id": "p", "type": "choice",
            "question": "A、B、C、D 入队，出队两次，E 入队，再出队三次。出队序列？",
            "options": ["A. ABCDE", "B. ABCED", "C. ABECD", "D. ABDCE"],
            "answer": "A" if retry and repaired else "B",
            "explanation": "按先进先出，依次取出 A、B、C、D、E。答案：A。"
        }]})
    monkeypatch.setattr(exercise, "chat", chat)
    if repaired:
        result = asyncio.run(exercise.generate_exercises(req))
        assert [(q.id, q.answer, q.knowledge_point_id) for q in result.questions] == [("q1", "A", "p")]
    else:
        with pytest.raises(HTTPException, match="一致性"):
            asyncio.run(exercise.generate_exercises(req))
    assert len(calls) == 2
