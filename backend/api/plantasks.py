"""复习计划任务接口。

任务按 ID 合并：模型新生成的计划不会覆盖用户手动移动/改状态的任务
（``manual=1`` 的任务在生成模式下会被跳过）。
"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from core.db import get_db
from store.repository import Repository

from .course_schemas import (
    PlanBatchResult,
    PlanTaskBatch,
    PlanTaskOut,
    PlanTaskUpdate,
)

router = APIRouter(prefix="/api/courses", tags=["plan"])


def _require_course(repo: Repository, course_id: str) -> None:
    if repo.get_course(course_id) is None:
        raise HTTPException(status_code=404, detail=f"课程不存在: {course_id}")


@router.post("/{course_id}/plan/tasks", response_model=PlanBatchResult)
def upsert_tasks(
    course_id: str,
    payload: PlanTaskBatch,
    conn: sqlite3.Connection = Depends(get_db),
):
    repo = Repository(conn)
    _require_course(repo, course_id)
    try:
        if payload.exam_date:
            for task in payload.tasks:
                if not task.kp_id or not repo.knowledge_belongs(course_id, task.kp_id):
                    raise ValueError("考试任务须关联本课程的知识点")
                if task.task_date >= payload.exam_date:
                    raise ValueError("复习任务应在考试日前安排")
            conn.execute("UPDATE courses SET exam_date = ? WHERE id = ?", (payload.exam_date, course_id))
        return repo.upsert_plan_tasks(
            course_id,
            [task.model_dump() for task in payload.tasks],
            manual=payload.manual,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{course_id}/plan/tasks", response_model=list[PlanTaskOut])
def list_tasks(
    course_id: str,
    status: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    conn: sqlite3.Connection = Depends(get_db),
):
    repo = Repository(conn)
    _require_course(repo, course_id)
    return repo.list_plan_tasks(
        course_id, status=status, date_from=date_from, date_to=date_to
    )


@router.patch("/{course_id}/plan/tasks/{task_id}", response_model=PlanTaskOut)
@router.put("/{course_id}/plan/tasks/{task_id}", response_model=PlanTaskOut)
def update_task(
    course_id: str,
    task_id: str,
    payload: PlanTaskUpdate,
    conn: sqlite3.Connection = Depends(get_db),
):
    """调整任务日期/标题/状态；一旦调整即标记为人工版本。"""
    repo = Repository(conn)
    _require_course(repo, course_id)
    fields = payload.model_dump(exclude_none=True)
    if not fields:
        raise HTTPException(status_code=400, detail="没有需要更新的字段")
    try:
        task = repo.update_plan_task(course_id, task_id, fields)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if task is None:
        raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
    return task


@router.delete("/{course_id}/plan/tasks/{task_id}", status_code=204)
def delete_task(
    course_id: str, task_id: str, conn: sqlite3.Connection = Depends(get_db)
):
    repo = Repository(conn)
    _require_course(repo, course_id)
    task = repo.get_plan_task(task_id)
    if task is None or task["course_id"] != course_id:
        raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
    if task_id.startswith("exam_"):
        # 考前计划按固定编号重排。保留用户的删除决定，防止下次生成时复活。
        repo.update_plan_task(course_id, task_id, {"status": "skipped"})
    else:
        conn.execute("DELETE FROM plan_tasks WHERE id = ?", (task_id,))
