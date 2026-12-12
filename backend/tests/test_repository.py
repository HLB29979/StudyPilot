from __future__ import annotations

import pytest

from core.mastery import AnswerRecord


def _course(repo):
    return repo.create_course("数据结构", "数据结构", "2027-01-10")


def _kp(repo, course_id, title="栈"):
    return repo.create_knowledge_point(course_id, title, title.lower(), "后进先出", 2)


def test_source_segments_and_knowledge_sources(repo):
    course = _course(repo)
    material = repo.create_material(course["id"], "讲义.md", "markdown", 20)
    segments = repo.add_source_segments(
        material["id"],
        [
            {"location_label": "第1页", "text": "栈是后进先出"},
            {"location_label": "第2页", "text": "队列是先进先出"},
        ],
    )
    assert [seg["location_label"] for seg in segments] == ["第1页", "第2页"]

    kp = _kp(repo, course["id"])
    repo.add_kp_source(kp["id"], segments[0]["id"], material["id"], "第1页")
    repo.add_kp_source(kp["id"], segments[0]["id"], material["id"], "第1页")  # 幂等

    knowledge = repo.list_knowledge(course["id"])
    assert len(knowledge["knowledge_points"]) == 1
    assert len(knowledge["knowledge_points"][0]["sources"]) == 1
    assert knowledge["knowledge_points"][0]["sources"][0]["material_name"] == "讲义.md"


def test_relations_are_deduplicated(repo):
    course = _course(repo)
    a = _kp(repo, course["id"], "栈")
    b = _kp(repo, course["id"], "队列")
    repo.add_relation(course["id"], b["id"], a["id"], "prerequisite")
    repo.add_relation(course["id"], b["id"], a["id"], "prerequisite")
    assert len(repo.list_knowledge(course["id"])["relations"]) == 1


def test_save_question_rejects_foreign_knowledge_point(repo):
    course = _course(repo)
    other = _course(repo)
    foreign_kp = _kp(repo, other["id"])
    with pytest.raises(ValueError):
        repo.save_questions(
            course["id"],
            [{"id": "q1", "knowledge_point_id": foreign_kp["id"], "type": "choice", "question": "?", "answer": "A"}],
        )


def test_answer_event_idempotency(repo):
    course = _course(repo)
    kp = _kp(repo, course["id"])
    repo.save_questions(
        course["id"],
        [{"id": "q1", "knowledge_point_id": kp["id"], "type": "choice", "question": "?", "answer": "A"}],
    )

    created, event = repo.add_answer_event(
        course["id"], "q1", kp["id"], "correct", "auto", "2026-01-01T00:00:00+00:00", "client-e1"
    )
    assert created is True
    assert event["result"] == "correct"

    created_again, same_event = repo.add_answer_event(
        course["id"], "q1", kp["id"], "correct", "auto", "2026-01-01T00:00:05+00:00", "client-e1"
    )
    assert created_again is False
    assert same_event["id"] == event["id"]
    assert len(repo.answer_records_by_kp(course["id"])[kp["id"]]) == 1


def test_mastery_override_can_be_reset(repo):
    course = _course(repo)
    kp = _kp(repo, course["id"])
    repo.set_override(course["id"], kp["id"], "unmastered", "课堂抽查")
    assert repo.get_overrides(course["id"])[kp["id"]]["level"] == "unmastered"
    assert repo.delete_override(course["id"], kp["id"]) is True
    assert repo.get_overrides(course["id"]) == {}


def test_plan_task_merge_preserves_manual_version(repo):
    course = _course(repo)
    first = repo.upsert_plan_tasks(
        course["id"],
        [{"id": "task_fixed", "task_date": "2026-12-01", "title": "复习栈"}],
        manual=False,
    )
    assert first["created"] == 1

    updated = repo.update_plan_task(
        course["id"], "task_fixed", {"task_date": "2026-12-03", "status": "done"}
    )
    assert updated["manual"] == 1
    assert updated["task_date"] == "2026-12-03"

    second = repo.upsert_plan_tasks(
        course["id"],
        [{"id": "task_fixed", "task_date": "2026-12-01", "title": "生成覆盖"}],
        manual=False,
    )
    assert second["skipped"] == 1
    task = repo.get_plan_task("task_fixed")
    assert task["task_date"] == "2026-12-03"
    assert task["title"] == "复习栈"
