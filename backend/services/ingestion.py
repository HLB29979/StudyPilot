"""课程资料入库：解析 → 分块提取 → 去重合并 → 写持久 ID。

这是计划书三个数据问题的汇合点：
1. 长课件按页/段分块，不再截断前 3000 字；
2. 知识点分配 kp_ 持久 ID，旧 ID 写进 kp_aliases；
3. 知识点与来源段落（文件/页码/段落）建立多对多映射。
"""

from __future__ import annotations

from typing import Awaitable, Callable

from core.chunking import DEFAULT_MAX_CHARS, chunk_segments
from core.kpmerge import ChunkExtraction, merge_chunk_results
from api.extract import extract_knowledge_chunk
from api.parser import detect_file_type, extract_segments
from store.repository import Repository

DEFAULT_MAX_CHUNKS = 20

# (text, subject, source_labels) -> (knowledge_points, relations)
ChunkExtractor = Callable[
    [str, str | None, list[str]], Awaitable[tuple[list[dict], list[dict]]]
]


class IngestionError(Exception):
    """资料入库失败；``material_id`` 用于让接口返回可追踪的资料记录。"""

    def __init__(self, message: str, material_id: str | None = None):
        super().__init__(message)
        self.material_id = material_id


async def default_extractor(
    text: str, subject: str | None, labels: list[str]
) -> tuple[list[dict], list[dict]]:
    result = await extract_knowledge_chunk(text, subject, labels)
    return (
        [kp.model_dump() for kp in result.knowledge_points],
        [rel.model_dump() for rel in result.relations],
    )


async def demo_extractor(
    text: str, subject: str | None, labels: list[str]
) -> tuple[list[dict], list[dict]]:
    """不调用模型的演示提取器，结果带「(演示)」前缀，避免与真实数据混淆。"""
    label = labels[0] if labels else "全文"
    return (
        [
            {
                "id": "k1",
                "title": f"(演示) {label} 要点",
                "description": text[:80],
                "difficulty": 2,
                "source": label,
            }
        ],
        [],
    )


async def ingest_material(
    repo: Repository,
    course_id: str,
    filename: str,
    content: bytes,
    subject: str | None = None,
    extractor: ChunkExtractor | None = None,
    max_chars: int = DEFAULT_MAX_CHARS,
    max_chunks: int = DEFAULT_MAX_CHUNKS,
    demo: bool = False,
) -> dict:
    """把一份资料解析、提取并合并进课程知识库。"""
    file_format = detect_file_type(filename)
    try:
        segments = extract_segments(content, filename)
    except ValueError as exc:
        raise IngestionError(str(exc)) from exc
    except Exception as exc:
        raise IngestionError(f"无法解析文件: {exc}") from exc

    char_count = sum(len(segment.text) for segment in segments)
    material = repo.create_material(course_id, filename, file_format, char_count)
    material_id = material["id"]

    stored_segments = repo.add_source_segments(material_id, segments)
    if not stored_segments:
        repo.update_material(material_id, status="failed", error="未检测到文字内容")
        raise IngestionError("该文件中未检测到文字内容", material_id)

    chunks = chunk_segments(stored_segments, max_chars=max_chars)
    processed_chunks = chunks[:max_chunks]
    truncated = len(chunks) > len(processed_chunks)

    if demo:
        extractor = demo_extractor
    extractor = extractor or default_extractor

    extractions: list[ChunkExtraction] = []
    warnings: list[str] = []
    for index, chunk in enumerate(processed_chunks):
        try:
            knowledge_points, relations = await extractor(
                chunk.labeled_text() if extractor is default_extractor else chunk.text,
                subject, chunk.labels
            )
        except Exception as exc:  # 单块失败不影响其他块，记录后继续
            warnings.append(f"第 {index + 1} 块提取失败：{exc}")
            continue
        extractions.append(
            ChunkExtraction(
                chunk_index=index,
                segments=chunk.segments,
                knowledge_points=knowledge_points,
                relations=relations,
            )
        )

    if not extractions:
        detail = "；".join(warnings) or "模型未返回结果"
        repo.update_material(material_id, status="failed", error=detail)
        raise IngestionError(f"所有分块都提取失败：{detail}", material_id)

    merged = merge_chunk_results(extractions)
    if not merged.points:
        repo.update_material(material_id, status="failed", error="未提取到知识点")
        raise IngestionError("未提取到知识点，请检查资料内容", material_id)

    alias_to_kp: dict[str, str] = {}
    created = merged_count = 0

    for point in merged.points:
        existing = repo.find_kp_by_title(course_id, point.title_key)
        if existing is not None:
            repo.merge_knowledge_point(
                existing["id"], point.description, point.difficulty
            )
            kp_id = existing["id"]
            merged_count += 1
        else:
            created_kp = repo.create_knowledge_point(
                course_id,
                title=point.title,
                title_key=point.title_key,
                description=point.description,
                difficulty=point.difficulty,
            )
            kp_id = created_kp["id"]
            created += 1

        source_hint = "、".join(sorted(point.source_labels))
        for segment_id in sorted(point.segment_ids):
            repo.add_kp_source(kp_id, segment_id, material_id, source_hint)

        for alias in point.aliases:
            repo.add_alias(course_id, material_id, alias, kp_id)
            alias_to_kp[alias] = kp_id

    relation_count = 0
    for source_alias, target_alias, relation_type in merged.relations:
        source_kp = alias_to_kp.get(source_alias)
        target_kp = alias_to_kp.get(target_alias)
        if source_kp and target_kp and source_kp != target_kp:
            repo.add_relation(course_id, source_kp, target_kp, relation_type)
            relation_count += 1

    meta = {
        "chunks_total": len(chunks),
        "chunks_processed": len(processed_chunks),
        "truncated": truncated,
        "warnings": warnings,
    }
    repo.update_material(material_id, status="extracted", error="", meta=meta)
    repo.touch_course(course_id)

    return {
        "material": repo.get_material(material_id),
        "created": created,
        "merged": merged_count,
        "relations": relation_count,
        "chunks_total": len(chunks),
        "chunks_processed": len(processed_chunks),
        "truncated": truncated,
        "warnings": warnings,
    }
