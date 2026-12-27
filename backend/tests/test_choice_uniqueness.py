"""单选题的本地判定、独立复核、补题及课程入库回归。"""
import asyncio
import json

import pytest
from fastapi import HTTPException

from api import exercise
from api.models import ExerciseRequest, Question
from core.grading import checked_choice_key, fifo_matches


FIFO = "元素A、B、C、D依次入队，入队过程中允许出队，则下列出队序列中不可能出现的是（ ）。"
OPTIONS = ["A. A、B、C、D", "B. B、A、C、D", "C. A、C、B、D", "D. D、C、B、A"]


def test_fifo_unique_solution():
    assert fifo_matches(FIFO, OPTIONS) == ["B", "C", "D"]
    assert checked_choice_key("D", OPTIONS, "答案：D。", stem=FIFO) is None
    positive = FIFO.replace("不可能", "可能")
    assert checked_choice_key("A", OPTIONS, "答案：A。", stem=positive) == "A"
    assert checked_choice_key("B", OPTIONS, "答案：B。", stem=positive) is None
    assert fifo_matches(FIFO.replace("队", "栈"), OPTIONS) is None
    assert fifo_matches("双端队列：" + FIFO, OPTIONS) is None
    assert fifo_matches(FIFO, ["A. AC", "B. BD"]) is None
    assert checked_choice_key("A", ["A. 队列", "B.  队列"], "答案：A。") is None


def make_item(stem="哪项是偶数？", key="A"):
    return dict(id="q", type="choice", question=stem, answer=key, knowledge_point_id="k",
                options=["A. 2", "B. 3", "C. 5", "D. 7"], explanation="答案：" + key + "。")


@pytest.mark.parametrize("flags", [
    [True, True, False, False], [False]*4, [False, True, False, False],
    [True, False], [1, 0, 0, 0], None, "A",
])
def test_incomplete_ambiguous_or_disagreeing_review_is_not_accepted(monkeypatch, flags):
    async def review(**kwargs):
        assert kwargs["system_prompt"] == exercise.REVIEW_PROMPT
        payload = json.loads(kwargs["messages"][0]["content"])
        assert set(payload["0"]) == {"question", "options"}
        return json.dumps({"0": flags})

    monkeypatch.setattr(exercise, "chat", review)
    question = Question(**make_item())
    accepted, rejected = asyncio.run(exercise._screen_choices([question]))
    assert not accepted and rejected == [question]


def test_mixed_batch_rechecks_replacement_and_preserves_other_items(monkeypatch):
    multi = dict(make_item("哪项是质数？", "B"), id="other")
    fill = dict(id="fill", type="fill", question="1+1=?", answer="2", knowledge_point_id="k")
    responses = iter([
        {"questions": [fill, make_item(), multi]},
        {"1": [True, False, False, False], "2": [False, True, True, True]},
        {"questions": [dict(multi, id="0")]},
        {"0": [False, True, True, True]},
    ])
    events = []

    async def chat(**kw):
        events.append(kw["system_prompt"])
        return json.dumps(next(responses))

    monkeypatch.setattr(exercise, "chat", chat)
    req = ExerciseRequest(subject="数学", knowledge_points=[{"id":"k"}], types=["choice","fill"], count=3)
    result = asyncio.run(exercise.generate_exercises(req))
    assert [q.id for q in result.questions] == ["fill", "q"]
    assert events == [exercise.EXERCISE_SYSTEM_PROMPT, exercise.REVIEW_PROMPT] * 2


def test_review_error_cannot_publish_unchecked_choices(monkeypatch):
    async def chat(**kw):
        if kw["system_prompt"] == exercise.REVIEW_PROMPT:
            return "invalid"
        return json.dumps({"questions": [make_item()]})

    monkeypatch.setattr(exercise, "chat", chat)
    req = ExerciseRequest(subject="数学", knowledge_points=[{"id":"k"}], types=["choice"])
    with pytest.raises(HTTPException, match="复核暂不可用"):
        asyncio.run(exercise.generate_exercises(req))


def test_course_rejects_d04_then_only_stores_and_grades_replacement(client, monkeypatch):
    base = "/api/courses/" + client.post("/api/courses", json={"title":"回归"}).json()["id"]
    client.post(base+"/materials?demo=true", files={"file": ("stack.txt", "队列".encode(), "text/plain")})
    kp = client.get(base+"/knowledge").json()["knowledge_points"][0]["id"]
    bad = dict(make_item(FIFO, "D"), options=OPTIONS, knowledge_point_id=kp)
    saved = client.post(base+"/questions", json={"questions":[bad]})
    assert saved.status_code == 400
    assert client.get(base+"/questions").json() == []

    responses = iter([
        {"questions":[bad]},
        {"questions":[dict(bad, id="0", question=FIFO.replace("不可能", "可能"),
                           answer="A", explanation="先进先出。答案：A。")]},
        {"0":[True, False, False, False]},
    ])

    async def chat(**kwargs):
        return json.dumps(next(responses))

    monkeypatch.setattr(exercise, "chat", chat)
    generated = client.post(base+"/exercise/generate", json={"count":1, "types":["choice"], "kp_id":kp})
    assert generated.status_code == 200 and generated.json()["saved"] == 1
    q, = client.get(base+"/questions").json()
    assert q["knowledge_point_id"] == kp and q["question"] != FIFO
    assert q["answer"] == "A"
    event = {"question_id":q["id"], "response":"A", "attempt_id":"d04", "client_event_id":"d04_0"}
    result = client.post(base+"/answers", json={"answers":[event]}).json()[0]
    assert result["result"] == "correct" and result["mastery"]["error_count"] == 0
    assert client.get(base+"/practice-history").json()[0]["result"] == "correct"
