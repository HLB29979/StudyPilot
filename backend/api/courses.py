"""课程、资料与知识库接口。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from core.db import get_db
from services.ingestion import IngestionError, ingest_material
from store.repository import Repository

from .course_schemas import (
    CourseCreate,
    CourseOut,
    IngestResult,
    KnowledgeOut,
    MaterialOut,
)
from .parser import MAX_UPLOAD_BYTES, SUPPORTED_EXTENSIONS

router = APIRouter(prefix="/api/courses", tags=["courses"])


def _require_course(repo: Repository, course_id: str) -> dict:
    course = repo.get_course(course_id)
    if course is None:
        raise HTTPException(status_code=404, detail=f"课程不存在: {course_id}")
    return course


@router.post("", response_model=CourseOut, status_code=201)
def create_course(payload: CourseCreate, conn: sqlite3.Connection = Depends(get_db)):
    """新建课程。课程是资料、知识点、题目、作答与计划的归属单元。"""
    repo = Repository(conn)
    return repo.create_course(payload.title, payload.subject, payload.exam_date)


@router.get("", response_model=list[CourseOut])
def list_courses(conn: sqlite3.Connection = Depends(get_db)):
    return Repository(conn).list_courses()


@router.get("/{course_id}", response_model=CourseOut)
def get_course(course_id: str, conn: sqlite3.Connection = Depends(get_db)):
    return _require_course(Repository(conn), course_id)


@router.delete("/{course_id}", status_code=204)
def delete_course(course_id: str, conn: sqlite3.Connection = Depends(get_db)):
    """删除课程及其全部资料、知识点、题目、作答与计划（外键级联）。"""
    repo = Repository(conn)
    _require_course(repo, course_id)
    conn.execute("DELETE FROM courses WHERE id = ?", (course_id,))


@router.post("/{course_id}/materials", response_model=IngestResult)
async def upload_material(
    course_id: str,
    file: UploadFile = File(...),
    demo: bool = False,
    conn: sqlite3.Connection = Depends(get_db),
):
    """上传资料并入库。

    - 正常模式调用大模型分段提取；
    - ``demo=true`` 使用带「(演示)」前缀的固定提取器，断网演示时用。
    """
    repo = Repository(conn)
    course = _require_course(repo, course_id)

    if not file.filename:
        raise HTTPException(status_code=400, detail="未选择文件")
    extension = Path(file.filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"不支持的文件格式 {extension}")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="文件为空")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="文件超过 50MB")

    try:
        return await ingest_material(
            repo,
            course_id,
            file.filename,
            content,
            subject=course["subject"] or None,
            demo=demo,
        )
    except IngestionError as exc:
        # 失败资料也要落盘，便于客户端展示原因与重试
        conn.commit()
        detail = str(exc)
        if exc.material_id:
            detail = f"{detail}（material_id={exc.material_id}）"
        raise HTTPException(status_code=422, detail=detail) from exc


@router.get("/{course_id}/materials", response_model=list[MaterialOut])
def list_materials(course_id: str, conn: sqlite3.Connection = Depends(get_db)):
    repo = Repository(conn)
    _require_course(repo, course_id)
    return repo.list_materials(course_id)


@router.get("/{course_id}/segments/{segment_id}")
def read_source(course_id: str, segment_id: int, conn: sqlite3.Connection = Depends(get_db)):
    row = conn.execute(
        """SELECT s.text, s.location_label, m.filename FROM source_segments s
           JOIN materials m ON m.id = s.material_id WHERE s.id = ? AND m.course_id = ?""",
        (segment_id, course_id),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="本课程未找到该来源")
    return dict(row)


@router.get("/{course_id}/knowledge", response_model=KnowledgeOut)
def get_knowledge(course_id: str, conn: sqlite3.Connection = Depends(get_db)):
    """返回课程知识点、来源位置与关系边。"""
    repo = Repository(conn)
    _require_course(repo, course_id)
    knowledge = repo.list_knowledge(course_id)
    return {"course_id": course_id, **knowledge}
