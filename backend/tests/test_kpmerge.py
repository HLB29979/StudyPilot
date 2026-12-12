from __future__ import annotations

from core.kpmerge import (
    ChunkExtraction,
    assign_sequential_ids,
    merge_chunk_results,
    normalize_title,
)


def test_normalize_title_handles_aliases_and_punctuation():
    assert normalize_title("栈（Stack）") == "栈"
    assert normalize_title("第3章 栈") == "栈"
    assert normalize_title(" 线性表: ") == "线性表"


def test_merge_same_concept_keeps_both_sources():
    chunks = [
        ChunkExtraction(
            chunk_index=0,
            segments=[{"id": 1, "location_label": "第1页", "text": "栈是后进先出"}],
            knowledge_points=[
                {"id": "k1", "title": "栈", "description": "后进先出", "difficulty": 2, "source": "第1页"}
            ],
            relations=[],
        ),
        ChunkExtraction(
            chunk_index=1,
            segments=[
                {"id": 2, "location_label": "第2页", "text": "栈（Stack）"},
                {"id": 3, "location_label": "第2页", "text": "队列"},
            ],
            knowledge_points=[
                {
                    "id": "k1",
                    "title": "栈（Stack）",
                    "description": "后进先出（LIFO）的线性表，只能在栈顶操作",
                    "difficulty": 4,
                    "source": "第2页",
                }
            ],
            relations=[],
        ),
    ]

    merged = merge_chunk_results(chunks)
    assert len(merged.points) == 1
    point = merged.points[0]
    assert point.aliases == ["c0:k1", "c1:k1"]
    assert point.segment_ids == {1, 2}
    assert point.difficulty == 3  # (2 + 4) / 2 四舍五入
    assert "LIFO" in point.description


def test_relations_are_namespaced_and_remapped():
    chunks = [
        ChunkExtraction(
            chunk_index=0,
            segments=[{"id": 1, "location_label": "第1页", "text": "栈与队列"}],
            knowledge_points=[
                {"id": "k1", "title": "栈", "description": "", "difficulty": 2},
                {"id": "k2", "title": "队列", "description": "", "difficulty": 2},
            ],
            relations=[{"source": "k2", "target": "k1", "type": "prerequisite"}],
        )
    ]

    merged = merge_chunk_results(chunks)
    assert merged.relations == [("c0:k2", "c0:k1", "prerequisite")]

    knowledge_points, relations = assign_sequential_ids(merged)
    assert [kp["title"] for kp in knowledge_points] == ["栈", "队列"]
    assert relations == [{"source": "k2", "target": "k1", "type": "prerequisite"}]
