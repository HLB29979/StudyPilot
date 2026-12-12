"""学习者画像：掌握度、薄弱点与人工修正。"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from core.db import get_db
from services.mastery_service import build_mastery_point, build_profile
from store.repository import Repository

from .course_schemas import MasteryPointOut, OverrideRequest, ProfileOut

router = APIRouter(prefix="/api/courses", tags=["profile"])


def _require_course(repo: Repository, course_id: str) -> None:
    if repo.get_course(course_id) is None:
        raise HTTPException(status_code=404, detail=f"课程不存在: {course_id}")


def _require_kp(repo: Repository, course_id: str, kp_id: str) -> dict:
    if not repo.knowledge_belongs(course_id, kp_id):
        raise HTTPException(status_code=404, detail=f"知识点不存在: {kp_id}")
    return repo.get_knowledge_point(kp_id)  # type: ignore[return-value]


def _point(repo: Repository, course_id: str, kp_id: str) -> dict:
    kp = _require_kp(repo, course_id, kp_id)
    records = repo.answer_records_by_kp(course_id).get(kp_id, [])
    overrides = repo.get_overrides(course_id)
    return build_mastery_point(repo, course_id, kp, records, overrides)


@router.get("/{course_id}/profile", response_model=ProfileOut)
def get_profile(course_id: str, conn: sqlite3.Connection = Depends(get_db)):
    """返回每个知识点的掌握度、判断依据与薄弱点清单。"""
    repo = Repository(conn)
    _require_course(repo, course_id)
    return build_profile(repo, course_id)


@router.put("/{course_id}/profile/{kp_id}", response_model=MasteryPointOut)
def override_mastery(
    course_id: str,
    kp_id: str,
    payload: OverrideRequest,
    conn: sqlite3.Connection = Depends(get_db),
):
    """人工修正掌握度。自动计算的结果仍保留在 computed_level。"""
    repo = Repository(conn)
    _require_course(repo, course_id)
    _require_kp(repo, course_id, kp_id)
    repo.set_override(course_id, kp_id, payload.level, payload.reason)
    return _point(repo, course_id, kp_id)


@router.delete("/{course_id}/profile/{kp_id}/override", response_model=MasteryPointOut)
def reset_mastery(
    course_id: str,
    kp_id: str,
    conn: sqlite3.Connection = Depends(get_db),
):
    """重置人工修正，恢复按作答自动计算的结果。"""
    repo = Repository(conn)
    _require_course(repo, course_id)
    _require_kp(repo, course_id, kp_id)
    repo.delete_override(course_id, kp_id)
    return _point(repo, course_id, kp_id)
