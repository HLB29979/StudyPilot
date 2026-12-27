"""知识点提取 API 路由。

按来源分段提取，不再只截取正文前 3000 字：
- 文件先由 parser 拆成「第几页 / 第几段」；
- chunking 按 3000 字左右分块；
- 每块单独调用模型，结果用归一化标题去重合并；
- 无状态的 /api/extract 返回 k1..kn；课程入库时改用持久 ID。
"""

from __future__ import annotations

import json
import re

from fastapi import APIRouter, HTTPException

from core.chunking import DEFAULT_MAX_CHARS, chunk_plain_text, chunk_segments
from core.kpmerge import ChunkExtraction, assign_sequential_ids, merge_chunk_results

from .llm_client import chat
from .models import ExtractRequest, ExtractResponse, KnowledgePoint, Relation
from .parser import ExtractedSegment

router = APIRouter(prefix="/api", tags=["extract"])

MAX_CHUNKS = 20

EXTRACT_SYSTEM_PROMPT = """你是一个教育知识提取专家。从用户提供的学习文本中，提取结构化的知识点体系。

请按以下 JSON 格式返回（不要加 markdown 代码块包裹，直接返回纯 JSON）：

{
  "subject": "科目名称",
  "knowledge_points": [
    {
      "id": "k1",
      "title": "最短路径问题",
      "description": "在带权图中寻找两点之间权值和最小的路径，经典算法包括Dijkstra和Floyd-Warshall",
      "difficulty": 3,
      "source": "第3页",
      "source_quote": "在带权图中寻找两点之间权值和最小的路径"
    }
  ],
  "relations": [
    {
      "source": "k1",
      "target": "k2",
      "type": "prerequisite"
    }
  ]
}

要求：
1. knowledge_points 列出所有关键知识点，每个用 id 唯一标识
2. relations 描述知识点间的前驱依赖关系（type=prerequisite）、组成关系（type=composition）、常见错误关系（type=error）
3. difficulty 1-5：1=记忆性常识/2=理解性/3=应用性/4=分析综合/5=评价创造
4. 不要遗漏文本中的重要概念，按逻辑层级组织
5. 如果文本是课程大纲或章节标题，按章节层级提取即可
6. source 必须复制支撑该知识点的正文上方【来源：…】中的位置标签，不能自行编号或跳过标题重新计数__SOURCE_HINT__
7. source_quote 逐字摘录同一段内支持该知识点的连续原文（建议 10 到 40 字），不含来源标签，禁止改写。"""


def _source_hint(labels: list[str] | None) -> str:
    if not labels:
        return "（没有给出标签时留空）"
    return "：" + "、".join(labels)


def _parse_json(raw: str) -> dict:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass
    raise HTTPException(status_code=502, detail=f"AI返回格式异常，无法解析: {raw[:200]}")


async def extract_knowledge_chunk(
    text: str,
    subject: str | None = None,
    source_labels: list[str] | None = None,
) -> ExtractResponse:
    """提取单个文本块的知识点。"""
    if not text.strip():
        raise HTTPException(status_code=400, detail="文本内容不能为空")

    subject_hint = f"（科目：{subject}）" if subject else ""
    origin = f"\n当前内容来源：{'、'.join(source_labels)}" if source_labels else ""
    user_prompt = f"""请从以下学习内容{subject_hint}中提取知识体系：

---内容开始---
{text}
---内容结束---
{origin}"""

    try:
        raw = await chat(
            messages=[{"role": "user", "content": user_prompt}],
            system_prompt=EXTRACT_SYSTEM_PROMPT.replace(
                "__SOURCE_HINT__", _source_hint(source_labels)
            ),
            temperature=0.2,
            max_tokens=4096,
            response_format={"type": "json_object"},
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM API 调用失败: {str(e)}")

    data = _parse_json(raw)
    kps = [KnowledgePoint(**kp) for kp in data.get("knowledge_points", [])]
    rels = [Relation(**r) for r in data.get("relations", [])]
    return ExtractResponse(
        subject=data.get("subject", subject or "未识别"),
        knowledge_points=kps,
        relations=rels,
        raw=raw,
    )


async def extract_knowledge_from_segments(
    segments: list[ExtractedSegment],
    subject: str | None = None,
    max_chars: int = DEFAULT_MAX_CHARS,
    max_chunks: int = MAX_CHUNKS,
) -> ExtractResponse:
    """分段 → 分块提取 → 合并，返回无状态的知识体系。"""
    items = [
        {"id": index, "location_label": seg.location_label, "text": seg.text}
        for index, seg in enumerate(segments, 1)
    ]
    chunks = chunk_segments(items, max_chars=max_chars)
    if not chunks:
        raise HTTPException(status_code=400, detail="文本内容不能为空")

    processed = chunks[:max_chunks]
    extractions: list[ChunkExtraction] = []
    raws: list[str] = []
    detected_subject = subject

    for index, chunk in enumerate(processed):
        result = await extract_knowledge_chunk(chunk.labeled_text(), subject, chunk.labels)
        if index == 0 and result.subject:
            detected_subject = result.subject
        raws.append(result.raw or "")
        extractions.append(
            ChunkExtraction(
                chunk_index=index,
                segments=chunk.segments,
                knowledge_points=[kp.model_dump() for kp in result.knowledge_points],
                relations=[rel.model_dump() for rel in result.relations],
            )
        )

    merged = merge_chunk_results(extractions)
    knowledge_points, relations = assign_sequential_ids(merged)
    return ExtractResponse(
        subject=detected_subject or "未识别",
        knowledge_points=[KnowledgePoint(**kp) for kp in knowledge_points],
        relations=[Relation(**rel) for rel in relations],
        raw="\n\n".join(raws) if raws else None,
    )


async def extract_knowledge_from_text(text: str, subject: str | None = None) -> ExtractResponse:
    """兼容旧调用的纯文本提取：按空行分段落，再走分块合并。"""
    if not text.strip():
        raise HTTPException(status_code=400, detail="文本内容不能为空")
    blocks = [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
    segments = [
        ExtractedSegment(location_label=f"第{i}段", text=block, para_no=i)
        for i, block in enumerate(blocks, 1)
    ] or [ExtractedSegment(location_label="全文", text=text)]
    return await extract_knowledge_from_segments(segments, subject=subject)


@router.post("/extract", response_model=ExtractResponse)
async def extract_knowledge(req: ExtractRequest):
    """从文本中提取结构化知识点"""
    return await extract_knowledge_from_text(req.text, req.subject)


@router.post("/extract/demo")
async def extract_demo():
    """用预设demo数据返回，方便前端开发时不需要调LLM"""
    return ExtractResponse(
        subject="数据结构",
        knowledge_points=[
            KnowledgePoint(id="k1", title="线性表", description="最基础的数据结构，元素呈线性排列", difficulty=1),
            KnowledgePoint(id="k2", title="栈", description="后进先出（LIFO）的线性表", difficulty=2),
            KnowledgePoint(id="k3", title="队列", description="先进先出（FIFO）的线性表", difficulty=2),
            KnowledgePoint(id="k4", title="二叉树", description="每个节点最多有两个子节点的树形结构", difficulty=3),
            KnowledgePoint(id="k5", title="图", description="由顶点和边组成，可表示复杂关系", difficulty=4),
            KnowledgePoint(id="k6", title="排序算法", description="将无序序列排列为有序序列的算法", difficulty=3),
        ],
        relations=[
            Relation(source="k2", target="k1", type="prerequisite"),
            Relation(source="k3", target="k1", type="prerequisite"),
            Relation(source="k4", target="k1", type="prerequisite"),
            Relation(source="k5", target="k4", type="prerequisite"),
            Relation(source="k6", target="k1", type="prerequisite"),
        ],
    )
