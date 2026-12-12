"""把分块提取结果合并成课程级知识点。

大模型每次只看到一块内容，返回的 ID 都是 k1/k2，不能直接当课程
知识点 ID。这里先按归一化标题去重，再把每个「旧 ID」记成
``c{块号}:{旧ID}`` 的别名；关系边也用别名重映射，等写库时再换成
持久 ID。这样同一概念来自两份资料时能保留两处来源，也不会因为
重新提取而打断作答记录。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

_TITLE_PUNCT_RE = re.compile(
    r"[\s　（）()【】\[\]{}《》<>：:，,。.、;；!！?？\"'“”‘’\-—_/\\|]+"
)


def normalize_title(title: str) -> str:
    """标题归一化：全角转半角、去括号补充与章节号、去空白标点。

    「栈（Stack）」「第3章 栈」都会归一到「栈」，避免同一概念因为
    写法不同被拆成两个知识点。
    """
    text = unicodedata.normalize("NFKC", title or "").strip().lower()
    text = re.sub(r"[（(][^）)]*[）)]", "", text)
    text = re.sub(r"^第[一二三四五六七八九十百\d]+[章节讲单元课部分]\s*", "", text)
    return _TITLE_PUNCT_RE.sub("", text)


@dataclass
class ChunkExtraction:
    """单块内容的提取结果。"""

    chunk_index: int
    segments: list[dict]
    knowledge_points: list[dict]
    relations: list[dict]


@dataclass
class MergedKnowledgePoint:
    title_key: str
    title: str
    description: str = ""
    difficulty_sum: int = 0
    difficulty_count: int = 0
    aliases: list[str] = field(default_factory=list)
    segment_ids: set[int] = field(default_factory=set)
    source_labels: set[str] = field(default_factory=set)
    order: int = 0

    @property
    def difficulty(self) -> int:
        if self.difficulty_count <= 0:
            return 3
        return int(self.difficulty_sum / self.difficulty_count + 0.5)


@dataclass
class MergedKnowledge:
    points: list[MergedKnowledgePoint] = field(default_factory=list)
    relations: list[tuple[str, str, str]] = field(default_factory=list)


def _clamp_difficulty(value: object) -> int:
    try:
        number = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 3
    return max(1, min(5, number))


def _segments_for(kp: dict, chunk: ChunkExtraction) -> list[dict]:
    """优先按模型给出的 source 定位到具体页/段，否则落到整块。

    一页里有多段时，再用知识点标题在段落原文里收窄一次，避免把
    同页无关段落也算成来源。
    """
    segments = chunk.segments
    hint = str(kp.get("source") or "").strip()
    if hint:
        matched = [
            seg
            for seg in segments
            if seg.get("location_label")
            and (hint in seg["location_label"] or seg["location_label"] in hint)
        ]
        if matched:
            segments = matched

    title = normalize_title(str(kp.get("title") or ""))
    if title and len(segments) > 1:
        narrowed = [
            seg for seg in segments if title in normalize_title(str(seg.get("text") or ""))
        ]
        if narrowed:
            segments = narrowed
    return segments


def merge_chunk_results(chunks: list[ChunkExtraction]) -> MergedKnowledge:
    """按标题去重合并多个分块的提取结果，并重映射关系边。"""
    by_key: dict[str, MergedKnowledgePoint] = {}
    merged = MergedKnowledge()
    seen_relations: set[tuple[str, str, str]] = set()

    for chunk in chunks:
        for position, kp in enumerate(chunk.knowledge_points):
            title = str(kp.get("title") or "").strip()
            if not title:
                continue
            title_key = normalize_title(title) or title
            raw_id = str(kp.get("id") or f"auto{position + 1}")
            alias = f"c{chunk.chunk_index}:{raw_id}"
            description = str(kp.get("description") or "").strip()
            difficulty = _clamp_difficulty(kp.get("difficulty", 3))
            locations = _segments_for(kp, chunk)

            point = by_key.get(title_key)
            if point is None:
                point = MergedKnowledgePoint(
                    title_key=title_key,
                    title=title,
                    description=description,
                    order=len(merged.points),
                )
                by_key[title_key] = point
                merged.points.append(point)

            if alias not in point.aliases:
                point.aliases.append(alias)
            if len(description) > len(point.description):
                point.description = description
            point.difficulty_sum += difficulty
            point.difficulty_count += 1
            for seg in locations:
                if seg.get("id") is not None:
                    point.segment_ids.add(int(seg["id"]))
                label = seg.get("location_label")
                if label:
                    point.source_labels.add(label)

        for relation in chunk.relations:
            source = str(relation.get("source") or "").strip()
            target = str(relation.get("target") or "").strip()
            if not source or not target:
                continue
            relation_type = str(relation.get("type") or "prerequisite")
            namespaced = (
                f"c{chunk.chunk_index}:{source}",
                f"c{chunk.chunk_index}:{target}",
                relation_type,
            )
            if namespaced[0] == namespaced[1] or namespaced in seen_relations:
                continue
            seen_relations.add(namespaced)
            merged.relations.append(namespaced)

    return merged


def assign_sequential_ids(
    merged: MergedKnowledge,
) -> tuple[list[dict], list[dict]]:
    """把合并结果编成 k1..kn，供无状态的 /api/extract 使用。

    有课程持久化时不要用这个函数，应写库换成 ``kp_`` 开头的持久 ID。
    """
    alias_to_id: dict[str, str] = {}
    knowledge_points: list[dict] = []
    for index, point in enumerate(merged.points, 1):
        new_id = f"k{index}"
        knowledge_points.append(
            {
                "id": new_id,
                "title": point.title,
                "description": point.description,
                "difficulty": point.difficulty,
                "source": "、".join(sorted(point.source_labels)) or None,
            }
        )
        for alias in point.aliases:
            alias_to_id[alias] = new_id

    relations: list[dict] = []
    for source, target, relation_type in merged.relations:
        source_id = alias_to_id.get(source)
        target_id = alias_to_id.get(target)
        if source_id and target_id and source_id != target_id:
            relations.append({"source": source_id, "target": target_id, "type": relation_type})
    return knowledge_points, relations
