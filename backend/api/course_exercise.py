"""课程自适应出题：读画像 → 分配题量 → 生成 → 带知识点归属落库。"""

from __future__ import annotations

import sqlite3
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException

from core.adaptive import allocate_questions, weak_point_ids, difficulty_hint
from core.grading import checked_choice_key
from core.db import get_db
from core.ids import PREFIX_QUESTION, new_id
from services.mastery_service import build_profile
from store.repository import Repository

from .course_schemas import CourseExerciseRequest, CourseExerciseResponse
from .exercise import TYPE_NAMES, generate_exercises
from .models import ExerciseRequest

router = APIRouter(prefix="/api/courses", tags=["exercise"])


@router.post("/{course_id}/exercise/generate", response_model=CourseExerciseResponse)
async def generate_course_exercise(
    course_id: str,
    payload: CourseExerciseRequest,
    conn: sqlite3.Connection = Depends(get_db),
):
    """按学习者画像出题，并把题目保存到课程题库。

    ``focus=auto`` 时按掌握度分配题量（未掌握 > 模糊 > 待评估 > 掌握）；
    ``focus=all`` 时覆盖全部知识点、题量平均。
    """
    repo = Repository(conn)
    course = repo.get_course(course_id)
    if course is None:
        raise HTTPException(status_code=404, detail=f"课程不存在: {course_id}")

    knowledge = repo.list_knowledge(course_id)
    knowledge_points = knowledge["knowledge_points"]
    if not knowledge_points:
        raise HTTPException(status_code=400, detail="课程还没有知识点，请先导入资料")

    if payload.kp_id:
        knowledge_points = [kp for kp in knowledge_points if kp["id"] == payload.kp_id]
        if not knowledge_points:
            raise HTTPException(status_code=400, detail="指定知识点不属于本课程")
    kp_ids = [kp["id"] for kp in knowledge_points]
    if payload.focus == "auto":
        profile = build_profile(repo, course_id)
        levels = {point["kp_id"]: point["level"] for point in profile["points"]}
        allocation = allocate_questions(payload.count, kp_ids, levels)
        weak = weak_point_ids(kp_ids, levels)
    else:
        allocation = {}
        weak = []

    request = ExerciseRequest(
        subject=course["title"] or course["subject"] or "课程",
        knowledge_points=[
            {
                "id": kp["id"],
                "title": kp["title"],
                "description": kp["description"],
                "difficulty": kp["difficulty"],
                "practice_hint": difficulty_hint(levels.get(kp["id"], "insufficient"))
                    if payload.focus == "auto" and payload.difficulty == "mixed" else "",
            }
            for kp in knowledge_points if not allocation or kp["id"] in allocation
        ],
        relations=knowledge["relations"],
        types=payload.types,
        difficulty=payload.difficulty,
        count=payload.count,
        weak_points=weak,
        allocation=allocation,
    )

    result = await generate_exercises(request)

    accepted = []
    used = Counter()
    seen = set()
    for question in result.questions:
        kp = question.knowledge_point_id
        stem = question.question.strip()
        if (kp not in kp_ids or not stem or stem in seen or not question.answer.strip()
                or question.type not in payload.types or len(accepted) >= payload.count):
            continue
        if allocation and used[kp] >= allocation.get(kp, 0):
            continue
        if question.type == "choice":
            key = checked_choice_key(question.answer, question.options, question.explanation,
                                     stem=question.question)
            if not key:
                continue
            question.answer = key
        question.id = new_id(PREFIX_QUESTION)
        seen.add(stem)
        used[kp] += 1
        accepted.append(question)
    saved = repo.save_questions(course_id, [q.model_dump() for q in accepted]) if accepted else []

    return CourseExerciseResponse(
        subject=result.subject,
        questions=accepted,
        type_stats=dict(Counter(TYPE_NAMES.get(q.type, q.type) for q in accepted)),
        allocation=allocation,
        weak_points=weak,
        saved=len(saved),
    )
