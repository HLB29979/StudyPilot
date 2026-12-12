from __future__ import annotations

import asyncio

import pytest

from services.ingestion import IngestionError, ingest_material

CONTENT = "栈是后进先出。\n\n队列是先进先出。".encode("utf-8")


async def fake_extractor(text, subject, labels):
    knowledge_points = []
    if "栈" in text:
        knowledge_points.append(
            {"id": "k1", "title": "栈", "description": "后进先出", "difficulty": 2, "source": labels[0]}
        )
    if "队列" in text:
        knowledge_points.append(
            {"id": "k2", "title": "队列", "description": "先进先出", "difficulty": 2, "source": labels[-1]}
        )
    relations = (
        [{"source": "k2", "target": "k1", "type": "prerequisite"}]
        if len(knowledge_points) == 2
        else []
    )
    return knowledge_points, relations


def test_ingest_assigns_stable_ids_and_sources(repo):
    course = repo.create_course("数据结构", "数据结构")
    first = asyncio.run(
        ingest_material(
            repo, course["id"], "笔记.txt", CONTENT, extractor=fake_extractor
        )
    )
    assert first["created"] == 2
    assert first["relations"] == 1
    assert first["material"]["status"] == "extracted"

    knowledge = repo.list_knowledge(course["id"])
    ids = {kp["title"]: kp["id"] for kp in knowledge["knowledge_points"]}
    assert ids["栈"].startswith("kp_")
    assert all(len(kp["sources"]) == 1 for kp in knowledge["knowledge_points"])

    material_id = first["material"]["id"]
    assert repo.resolve_alias(course["id"], material_id, "c0:k1") == ids["栈"]
    assert repo.resolve_alias(course["id"], material_id, "c0:k2") == ids["队列"]

    # 同一概念再次导入：沿用持久 ID，来源增加到两处
    second = asyncio.run(
        ingest_material(
            repo, course["id"], "重复笔记.txt", CONTENT, extractor=fake_extractor
        )
    )
    assert second["created"] == 0
    assert second["merged"] == 2

    knowledge = repo.list_knowledge(course["id"])
    assert len(knowledge["knowledge_points"]) == 2
    stack = next(kp for kp in knowledge["knowledge_points"] if kp["title"] == "栈")
    assert stack["id"] == ids["栈"]
    assert len(stack["sources"]) == 2


def test_ingest_records_failure(repo):
    course = repo.create_course("数据结构", "数据结构")

    async def broken(text, subject, labels):
        raise RuntimeError("模型超时")

    with pytest.raises(IngestionError) as exc_info:
        asyncio.run(
            ingest_material(repo, course["id"], "笔记.txt", CONTENT, extractor=broken)
        )
    assert "所有分块都提取失败" in str(exc_info.value)

    materials = repo.list_materials(course["id"])
    assert len(materials) == 1
    assert materials[0]["status"] == "failed"
    assert "模型超时" in materials[0]["error"]


def test_long_text_is_chunked_and_can_be_truncated(repo):
    course = repo.create_course("数据结构", "数据结构")
    content = ("栈和队列都是线性表。" * 500).encode("utf-8")  # 约 5000 字

    result = asyncio.run(
        ingest_material(
            repo,
            course["id"],
            "长文.txt",
            content,
            extractor=fake_extractor,
            max_chars=1000,
            max_chunks=2,
        )
    )
    assert result["chunks_total"] > 2
    assert result["chunks_processed"] == 2
    assert result["truncated"] is True
