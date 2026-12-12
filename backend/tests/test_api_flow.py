from __future__ import annotations

from core.db import db_session
from core.kpmerge import normalize_title
from store.repository import Repository


def _add_kp(course_id: str, title: str = "栈") -> dict:
    with db_session() as conn:
        repo = Repository(conn)
        return repo.create_knowledge_point(
            course_id, title, normalize_title(title), "后进先出", 2
        )


def _create_course(client, title: str = "数据结构") -> dict:
    response = client.post(
        "/api/courses",
        json={"title": title, "subject": title, "exam_date": "2027-01-10"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _save_choice(client, course_id: str, kp_id: str) -> dict:
    response = client.post(
        f"/api/courses/{course_id}/questions",
        json={
            "questions": [
                {
                    "id": "q1",
                    "knowledge_point_id": kp_id,
                    "type": "choice",
                    "question": "下列哪种结构是后进先出？",
                    "options": ["A. 队列", "B. 栈"],
                    "answer": "B",
                    "explanation": "栈是 LIFO",
                    "difficulty": 1,
                }
            ]
        },
    )
    assert response.status_code == 200, response.text
    return response.json()[0]


def _submit(client, course_id: str, response_text: str, event_id: str, answered_at: str):
    response = client.post(
        f"/api/courses/{course_id}/answers",
        json={
            "answers": [
                {
                    "question_id": "q1",
                    "response": response_text,
                    "client_event_id": event_id,
                    "answered_at": answered_at,
                }
            ]
        },
    )
    assert response.status_code == 200, response.text
    return response.json()[0]


def test_answer_to_mastery_and_manual_override(client):
    course = _create_course(client)
    course_id = course["id"]
    kp = _add_kp(course_id)
    saved_question = _save_choice(client, course_id, kp["id"])
    assert saved_question["knowledge_point_id"] == kp["id"]

    first = _submit(client, course_id, "B", "e1", "2026-11-24T10:00:00+00:00")
    assert first["result"] == "correct"
    assert first["created"] is True
    assert first["mastery"]["level"] == "insufficient"

    # 重复提交同一事件只计一次
    repeat = _submit(client, course_id, "B", "e1", "2026-11-24T10:00:00+00:00")
    assert repeat["created"] is False
    assert repeat["mastery"]["answer_count"] == 1

    wrong = _submit(client, course_id, "A", "e2", "2026-11-24T10:01:00+00:00")
    assert wrong["result"] == "incorrect"
    assert wrong["mastery"]["level"] == "fuzzy"

    right_once = _submit(client, course_id, "B", "e3", "2026-11-24T10:02:00+00:00")
    assert right_once["mastery"]["level"] == "fuzzy"

    right_twice = _submit(client, course_id, "B", "e4", "2026-11-24T10:03:00+00:00")
    assert right_twice["mastery"]["level"] == "mastered"
    assert right_twice["mastery"]["consecutive_correct"] == 2

    profile = client.get(f"/api/courses/{course_id}/profile").json()
    assert profile["summary"]["mastered"] == 1
    assert profile["summary"]["answered_points"] == 1
    assert profile["weak_points"] == []

    override = client.put(
        f"/api/courses/{course_id}/profile/{kp['id']}",
        json={"level": "unmastered", "reason": "课堂抽查未通过"},
    )
    assert override.status_code == 200
    override = override.json()
    assert override["level"] == "unmastered"
    assert override["source"] == "manual"
    assert override["computed_level"] == "mastered"
    assert override["rule"] == "课堂抽查未通过"

    profile = client.get(f"/api/courses/{course_id}/profile").json()
    assert [point["kp_id"] for point in profile["weak_points"]] == [kp["id"]]

    reset = client.delete(
        f"/api/courses/{course_id}/profile/{kp['id']}/override"
    ).json()
    assert reset["level"] == "mastered"
    assert reset["source"] == "auto"


def test_subjective_question_requires_self_result(client):
    course = _create_course(client)
    course_id = course["id"]
    kp = _add_kp(course_id)
    response = client.post(
        f"/api/courses/{course_id}/questions",
        json={
            "questions": [
                {
                    "id": "q2",
                    "knowledge_point_id": kp["id"],
                    "type": "short",
                    "question": "简述栈和队列的区别。",
                    "answer": "栈 LIFO，队列 FIFO。",
                }
            ]
        },
    )
    assert response.status_code == 200

    missing = client.post(
        f"/api/courses/{course_id}/answers",
        json={"answers": [{"question_id": "q2", "response": "我的回答"}]},
    )
    assert missing.status_code == 400

    graded = client.post(
        f"/api/courses/{course_id}/answers",
        json={
            "answers": [
                {
                    "question_id": "q2",
                    "response": "我的回答",
                    "self_result": "correct",
                    "client_event_id": "s1",
                    "answered_at": "2026-11-24T11:00:00+00:00",
                }
            ]
        },
    )
    assert graded.status_code == 200
    assert graded.json()[0]["method"] == "self"
    assert graded.json()[0]["result"] == "correct"


def test_question_must_belong_to_same_course(client):
    course = _create_course(client)
    other = _create_course(client, "另一门课")
    foreign_kp = _add_kp(other["id"], "队列")

    response = client.post(
        f"/api/courses/{course['id']}/questions",
        json={
            "questions": [
                {
                    "id": "q1",
                    "knowledge_point_id": foreign_kp["id"],
                    "type": "choice",
                    "question": "?",
                    "answer": "A",
                }
            ]
        },
    )
    assert response.status_code == 400


def test_demo_material_upload_builds_knowledge_base(client):
    course = _create_course(client)
    response = client.post(
        f"/api/courses/{course['id']}/materials?demo=true",
        files={
            "file": (
                "笔记.md",
                "# 栈\n\n后进先出\n\n# 队列\n\n先进先出".encode("utf-8"),
                "text/markdown",
            )
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["created"] >= 1
    assert result["material"]["status"] == "extracted"

    knowledge = client.get(f"/api/courses/{course['id']}/knowledge").json()
    assert knowledge["knowledge_points"]
    assert knowledge["knowledge_points"][0]["sources"]
    assert knowledge["knowledge_points"][0]["sources"][0]["location_label"]


def test_course_exercise_uses_profile_and_persists(client, monkeypatch):
    import api.course_exercise as course_exercise
    from api.models import ExerciseResponse, Question

    course = _create_course(client)
    course_id = course["id"]
    weak_kp = _add_kp(course_id, "栈")
    fuzzy_kp = _add_kp(course_id, "队列")

    client.put(
        f"/api/courses/{course_id}/profile/{weak_kp['id']}",
        json={"level": "unmastered", "reason": "连续答错"},
    )
    client.put(
        f"/api/courses/{course_id}/profile/{fuzzy_kp['id']}",
        json={"level": "fuzzy", "reason": "先错后对"},
    )

    captured = {}

    async def fake_generate(request):
        captured["allocation"] = request.allocation
        captured["weak_points"] = request.weak_points
        target = max(request.allocation, key=request.allocation.get)
        return ExerciseResponse(
            subject=request.subject,
            questions=[
                Question(
                    id="q1",
                    knowledge_point_id=target,
                    type="choice",
                    question="测试题",
                    options=["A. 对", "B. 错"],
                    answer="A",
                    difficulty=1,
                )
            ],
            type_stats={"选择题": 1},
        )

    monkeypatch.setattr(course_exercise, "generate_exercises", fake_generate)

    response = client.post(
        f"/api/courses/{course_id}/exercise/generate",
        json={"types": ["choice"], "count": 3},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["saved"] == 1
    assert data["allocation"] == {weak_kp["id"]: 2, fuzzy_kp["id"]: 1}
    assert data["weak_points"] == [weak_kp["id"], fuzzy_kp["id"]]
    assert captured["allocation"] == data["allocation"]

    # 题目已落库，返回的 ID 是持久题目 ID
    assert data["questions"][0]["id"].startswith("q_")
    detail = client.get(f"/api/courses/{course_id}").json()
    assert detail["question_count"] == 1


def test_plan_task_merge_via_api(client):
    course = _create_course(client)
    course_id = course["id"]

    created = client.post(
        f"/api/courses/{course_id}/plan/tasks",
        json={
            "tasks": [
                {"id": "task_fixed", "task_date": "2026-12-01", "title": "复习栈"}
            ],
            "manual": False,
        },
    )
    assert created.status_code == 200
    assert created.json()["created"] == 1

    moved = client.patch(
        f"/api/courses/{course_id}/plan/tasks/task_fixed",
        json={"task_date": "2026-12-03", "status": "done"},
    )
    assert moved.status_code == 200
    assert moved.json()["manual"] == 1

    regenerated = client.post(
        f"/api/courses/{course_id}/plan/tasks",
        json={
            "tasks": [
                {"id": "task_fixed", "task_date": "2026-12-01", "title": "生成覆盖"}
            ],
            "manual": False,
        },
    )
    assert regenerated.json()["skipped"] == 1

    tasks = client.get(f"/api/courses/{course_id}/plan/tasks").json()
    assert tasks[0]["task_date"] == "2026-12-03"
    assert tasks[0]["title"] == "复习栈"
    assert tasks[0]["status"] == "done"
