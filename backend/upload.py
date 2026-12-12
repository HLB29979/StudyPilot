"""无状态文件上传与知识点提取接口（纯 JSON API，由鸿蒙客户端调用）。

需要持久化课程、来源和画像时请改用 ``/api/courses/{id}/materials``。
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from api.extract import extract_knowledge_from_segments
from api.models import ExtractResponse, KnowledgePoint, Relation
from api.parser import (
    MAX_UPLOAD_BYTES,
    SUPPORTED_EXTENSIONS,
    extract_segments,
)

router = APIRouter(prefix="/api", tags=["upload"])


@router.post("/upload", response_model=ExtractResponse)
async def upload_file(file: UploadFile = File(...), demo: bool = False):
    if not file.filename:
        raise HTTPException(status_code=400, detail="未选择文件")
    extension = Path(file.filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"不支持的文件格式 {extension}")

    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="文件超过 50MB")
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="文件为空")

    try:
        segments = extract_segments(content, file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"无法解析文件: {exc}") from exc

    if not any(segment.text.strip() for segment in segments):
        raise HTTPException(status_code=422, detail="该文件中未检测到文字内容")

    if demo:
        # 明确标记为演示数据，避免与真实提取结果混淆
        return ExtractResponse(
            subject=file.filename,
            knowledge_points=[
                KnowledgePoint(
                    id="k1",
                    title="(演示) 知识点1",
                    description="文件中检测到的概念",
                    difficulty=1,
                    source="演示",
                )
            ],
            relations=[],
        )

    return await extract_knowledge_from_segments(segments, subject=file.filename)
