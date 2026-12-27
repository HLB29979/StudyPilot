"""跨端题号、任务时刻、旧库升级。全部使用隔离的本地 SQLite。"""

import sqlite3

from core.db import init_db


def course(client, title):
    response = client.post("/api/courses", json={"title": title})
    assert response.status_code == 201
    return "/api/courses/" + response.json()["id"]


def test_second_device_reads_only_saved_questions_for_selected_course(client):
    base = course(client, "数据结构")
    other = course(client, "计算机网络")
    upload = client.post(
        base + "/materials?demo=true",
        files={"file": ("stack.txt", "栈".encode(), "text/plain")},
    )
    assert upload.status_code == 200
    kp = client.get(base + "/knowledge").json()["knowledge_points"][0]["id"]
    question = {
        "type": "choice", "question": "哪种结构后进先出？",
        "options": ["A. 栈", "B. 队列"], "answer": "A", "knowledge_point_id": kp,
    }
    saved = client.post(base + "/questions", json={"questions": [question]})
    assert saved.status_code == 200
    received = client.get(base + "/questions").json()
    assert received == saved.json()
    assert received[0]["knowledge_point_id"] == kp
    assert client.get(other + "/questions").json() == []
    assert client.get("/api/courses/missing/questions").status_code == 404

    answer = {"question_id": received[0]["id"], "response": "A", "client_event_id": "paper-1_0"}
    for expected in (True, False):
        result = client.post(base + "/answers", json={"answers": [answer]}).json()[0]
        assert result["created"] is expected
        assert result["mastery"]["answer_count"] == 1


def test_task_clock_stage_and_deletion_roundtrip(client):
    path = course(client, "复习") + "/plan/tasks"
    task = {"task_date": "2027-01-01", "due_at": 1798801200000, "stage": 2, "title": "栈"}
    result = client.post(path, json={"tasks": [task], "manual": True})
    assert result.status_code == 200
    key = path + "/" + result.json()["tasks"][0]["id"]
    row = client.get(path).json()[0]
    assert (row["due_at"], row["stage"]) == (task["due_at"], 2)
    later = task["due_at"] + 86400000
    assert client.put(key, json={"task_date": "2027-01-02", "due_at": later}).status_code == 200
    assert client.get(path).json()[0]["due_at"] == later
    assert client.patch(key, json={"stage": 5}).status_code == 422
    legacy = client.patch(key, json={"task_date": "2027-01-03"}).json()
    assert legacy["due_at"] is None and legacy["stage"] == 2
    assert client.delete(key).status_code == 204
    assert client.get(path).json() == []


def test_migration_preserves_old_tasks_and_can_be_repeated(tmp_path):
    db = tmp_path / "old.db"
    with sqlite3.connect(db) as conn:
        conn.execute("""CREATE TABLE plan_tasks(
            id TEXT PRIMARY KEY, course_id TEXT, kp_id TEXT, task_date TEXT,
            title TEXT, status TEXT, manual INTEGER, updated_at TEXT)""")
        conn.execute("INSERT INTO plan_tasks(id,course_id,task_date,title) VALUES('t','c','2027-01-01','旧计划')")
    init_db(db)
    init_db(db)
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT title, task_date, stage, due_at FROM plan_tasks").fetchall() == [
            ("旧计划", "2027-01-01", 0, None)
        ]
