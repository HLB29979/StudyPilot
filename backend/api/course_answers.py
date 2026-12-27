"""题目保存与作答接口。"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from core.db import get_db
from core.grading import checked_choice_key, choice_key, grade_answer
from core.timeutil import utc_now_iso
from services.mastery_service import build_mastery_point
from store.repository import Repository

from .course_schemas import (
    AnswerBatch,
    AnswerResult,
    QuestionBatch,
    QuestionOut,
)

router = APIRouter(prefix="/api/courses", tags=["answers"])


def _require_course(repo: Repository, course_id: str) -> dict:
    course = repo.get_course(course_id)
    if course is None:
        raise HTTPException(status_code=404, detail=f"课程不存在: {course_id}")
    return course


def _question_out(row: dict) -> dict:
    return {
        "id": row["id"],
        "course_id": row["course_id"],
        "knowledge_point_id": row["kp_id"],
        "type": row["type"],
        "question": row["question"],
        "options": row["options"],
        "answer": ((choice_key(row["answer"], row["options"]) or row["answer"])
                   if row["type"] == "choice" else row["answer"]),
        "explanation": row["explanation"],
        "difficulty": row["difficulty"],
        "created_at": row["created_at"],
    }


@router.get("/{course_id}/questions", response_model=list[QuestionOut])
def list_questions(course_id: str, conn: sqlite3.Connection = Depends(get_db)):
    """按课程恢复已保存的题库，沿用原题号。"""
    repo = Repository(conn)
    _require_course(repo, course_id)
    return [_question_out(row) for row in repo.list_questions(course_id)]


@router.get("/{course_id}/practice-history")
def practice_history(course_id: str, conn: sqlite3.Connection = Depends(get_db)):
    """仅恢复有明确场次和作答顺序的试卷，老记录继续参与原画像统计。"""
    _require_course(Repository(conn), course_id)
    rows = conn.execute(
        """SELECT attempt_id, position, question_id, response, result, answered_at,
                  mode, spent_seconds FROM answer_events
           WHERE course_id = ? AND attempt_id != ''
           ORDER BY attempt_id, position""", (course_id,)
    )
    return [dict(row) for row in rows]


@router.post("/{course_id}/questions", response_model=list[QuestionOut])
def save_questions(
    course_id: str,
    payload: QuestionBatch,
    conn: sqlite3.Connection = Depends(get_db),
):
    """保存生成的题目，并校验知识点归属。

    题目带 ``knowledge_point_id`` 后，作答才能累计到掌握度；
    未关联知识点的题目仍可保存，但提交作答时会被拒绝。
    """
    repo = Repository(conn)
    _require_course(repo, course_id)
    for question in payload.questions:
        if question.type == "choice" and not checked_choice_key(
            question.answer, question.options, question.explanation, stem=question.question
        ):
            raise HTTPException(status_code=400, detail="单选题选项无效、答案不唯一或与解析冲突，请核对后保存")
    try:
        saved = repo.save_questions(
            course_id, [question.model_dump() for question in payload.questions]
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [_question_out(row) for row in saved]


@router.post("/{course_id}/answers", response_model=list[AnswerResult])
def submit_answers(
    course_id: str,
    payload: AnswerBatch,
    conn: sqlite3.Connection = Depends(get_db),
):
    """提交作答并返回即时掌握度。

    客观题由服务端按参考答案判分；主观题必须由客户端提交
    ``self_result``。同一 ``client_event_id`` 重复提交只记一次。
    """
    repo = Repository(conn)
    _require_course(repo, course_id)

    results: list[dict] = []
    overrides = repo.get_overrides(course_id)

    for item in payload.answers:
        question = repo.get_question(item.question_id)
        if question is None or question["course_id"] != course_id:
            raise HTTPException(
                status_code=404, detail=f"题目不存在: {item.question_id}"
            )
        kp_id = question["kp_id"]
        if not kp_id:
            raise HTTPException(
                status_code=400,
                detail=f"题目 {item.question_id} 未关联知识点，无法累计掌握度",
            )

        try:
            result, method = grade_answer(question, item.response, item.self_result)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        answered_at = item.answered_at or utc_now_iso()
        if item.attempt_id and item.client_event_id != f"{item.attempt_id}_{item.position}":
            raise HTTPException(status_code=400, detail="作答编号与场次或题序不一致")
        created, event = repo.add_answer_event(
            course_id=course_id,
            question_id=item.question_id,
            kp_id=kp_id,
            result=result,
            method=method,
            answered_at=answered_at,
            client_event_id=item.client_event_id,
            attempt_id=item.attempt_id, position=item.position, response=item.response if item.attempt_id else "",
            spent_seconds=item.spent_seconds, mode=item.mode,
        )
        if event["question_id"] != item.question_id:
            raise HTTPException(status_code=409, detail="同一作答编号不能用于不同题目")

        kp = repo.get_knowledge_point(kp_id)
        records = repo.answer_records_by_kp(course_id).get(kp_id, [])
        mastery = build_mastery_point(repo, course_id, kp, records, overrides)
        results.append(
            {
                "event_id": event["id"],
                "created": created,
                "question_id": item.question_id,
                "kp_id": kp_id,
                "result": event["result"],
                "method": event["method"],
                "mastery": mastery,
            }
        )

    return results


@router.get("/{course_id}/answers")
def list_answers(
    course_id: str,
    kp_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    conn: sqlite3.Connection = Depends(get_db),
):
    repo = Repository(conn)
    _require_course(repo, course_id)
    return repo.list_answers(course_id, kp_id=kp_id, limit=limit)
