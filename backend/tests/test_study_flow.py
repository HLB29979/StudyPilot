"""学习流程的离线验证，不访问模型或用户数据库。"""
from io import BytesIO
from zipfile import ZipFile

from api import course_exercise
from api.models import ExerciseResponse, Question
from core.grading import choice_key


def setup_course(client):
    course = client.post("/api/courses", json={"title": "数据结构"}).json()
    path = "/api/courses/" + course["id"]
    data = client.post(path + "/materials?demo=true",
                       files={"file": ("stack.txt", "栈先进后出".encode(), "text/plain")})
    assert data.status_code == 200
    kp = client.get(path + "/knowledge").json()["knowledge_points"][0]
    return path, kp


def test_generated_batch_keeps_only_graded_saved_questions(client, monkeypatch):
    base, kp = setup_course(client)
    point = kp["id"]
    profile = base + "/profile/" + point
    assert client.put(profile, json={"level": "unmastered"}).status_code == 200

    async def generate(req):
        assert len(req.knowledge_points) == 1
        assert "基础题" in req.knowledge_points[0]["practice_hint"]
        items = [
            ("正确归属", point, "B. 栈"), ("归属丢失", None, "A"), ("串课", "unknown", "A"),
            ("无效答案", point, "D"), ("正确归属", point, "B"), ("文字答案", point, "栈"),
        ]
        return ExerciseResponse(subject="数据结构", questions=[
            Question(id="model", type="choice", question=stem, knowledge_point_id=key,
                     options=["队列", "栈"], answer=answer)
            for stem, key, answer in items
        ], type_stats={})

    monkeypatch.setattr(course_exercise, "generate_exercises", generate)
    body = {"kp_id": point, "count": 6}
    data = client.post(base + "/exercise/generate", json=body).json()
    assert data["saved"] == 2 and sum(data["type_stats"].values()) == 2
    assert [q["answer"] for q in data["questions"]] == ["B", "B"]
    assert {q["id"] for q in data["questions"]} == {q["id"] for q in client.get(base + "/questions").json()}
    assert client.post(base + "/exercise/generate", json={"kp_id": "bad"}).status_code == 400
    assert client.delete(profile + "/override").json()["source"] == "auto"
    assert choice_key("Ｂ．栈", ["A. 队列", "B. 栈"]) == "B"
    assert choice_key("栈", ["栈", "栈"]) is None


def test_history_roundtrip_retry_and_new_attempt(client):
    base, kp = setup_course(client)
    saved = client.post(base + "/questions", json={"questions": [
        {"knowledge_point_id": kp["id"], "question": "哪项后进先出？",
         "answer": "栈", "options": ["队列", "栈"]}
    ]}).json()[0]
    payload = {"question_id": saved["id"], "client_event_id": "paper_0", "attempt_id": "paper",
               "position": 0, "mode": 1, "response": "B", "spent_seconds": 31,
               "answered_at": "2027-01-01T12:22:30.000Z"}
    for created in (True, False):
        item = client.post(base + "/answers", json={"answers": [payload]}).json()[0]
        assert item["created"] is created
        assert item["result"] == "correct" and item["mastery"]["answer_count"] == 1
    history = client.get(base + "/practice-history").json()
    assert len(history) == 1
    for key in ("mode", "spent_seconds", "attempt_id", "answered_at", "response", "position"):
        assert history[0][key] == payload[key]
    payload["attempt_id"] = "next"
    assert client.post(base + "/answers", json={"answers": [payload]}).status_code == 400
    payload["client_event_id"] = "next_0"
    assert client.post(base + "/answers", json={"answers": [payload]}).json()[0]["mastery"]["answer_count"] == 2


def test_exam_plan_dates_and_manual_edits(client):
    base, kp = setup_course(client)
    assert client.post("/api/courses", json={"title": "   "}).status_code == 422
    assert client.post("/api/courses", json={"title": "课程", "exam_date": "2027-02-29"}).status_code == 422
    path = base + "/plan/tasks"
    task = {"task_date": "2027-02-30", "kp_id": kp["id"], "id": "exam_stable", "title": "考前复习"}
    plan = {"tasks": [task], "exam_date": "2027-03-20"}
    assert client.post(path, json=plan).status_code == 422
    task["task_date"] = "2027-03-20"
    assert client.post(path, json=plan).status_code == 400
    assert client.get(base).json()["exam_date"] == ""
    task["task_date"] = "2027-03-01"
    assert client.post(path, json=plan).json()["created"] == 1
    assert client.get(base).json()["exam_date"] == plan["exam_date"]
    assert client.post(path, json=plan).json()["updated"] == 1
    assert client.put(path + "/exam_stable", json={"task_date": "2027-13-01"}).status_code == 422
    client.put(path + "/exam_stable", json={"task_date": "2027-03-05"})
    assert client.post(path, json=plan).json()["skipped"] == 1
    assert client.get(path).json()[0]["task_date"] == "2027-03-05"
    assert client.delete(path + "/exam_stable").status_code == 204
    assert client.post(path, json=plan).json()["skipped"] == 1
    assert client.get(path + "?status=pending").json() == []


def test_source_is_scoped_to_course(client):
    base, kp = setup_course(client)
    other, _ = setup_course(client)
    segment = "/segments/" + str(kp["sources"][0]["segment_id"])
    assert "先进后出" in client.get(base + segment).json()["text"]
    assert client.get(other + segment).status_code == 404


def test_word_conversion_preserves_preview(client):
    response = client.post("/api/export/document",
                           json={"title": "练习题与解析", "content": "## 第 1 题\n后进先出\n参考答案 B"})
    assert response.status_code == 200
    with ZipFile(BytesIO(response.content)) as docx:
        xml = docx.read("word/document.xml").decode()
        for part in ("练习题与解析", "第 1 题", "后进先出", "参考答案 B"):
            assert part in xml
