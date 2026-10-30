"""多源知识融合 API"""

from __future__ import annotations
import json
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .models import ExtractResponse, KnowledgePoint, Relation
from .llm_client import chat

router = APIRouter(prefix="/api", tags=["merge"])

MERGE_SYSTEM_PROMPT = """你是一个教育知识融合专家。你将收到多个来源提取的知识体系，请将它们合并为一个统一的、无冗余的知识体系。

合并规则：
1. 去除重复知识点（名称相似或含义相同，如"线性表"和"顺序表"保留一个）
2. 合并关系边，确保依赖关系完整
3. difficulty 取各来源的平均值（四舍五入）
4. 重新编号 id（从 k1 开始按顺序）
5. 如果某知识点在不同来源中有不同描述，保留更详细的那一个

请按以下 JSON 格式返回（纯 JSON，不要 markdown 包裹）：

{
  "subject": "综合科目名称",
  "knowledge_points": [
    {
      "id": "k1",
      "title": "知识点名称",
      "description": "综合描述",
      "difficulty": 3
    }
  ],
  "relations": [
    { "source": "k1", "target": "k2", "type": "prerequisite" }
  ]
}"""


class SourceItem(BaseModel):
    """单条知识源"""
    source_type: str = Field(description="来源类型: ppt / text")
    source_name: str = Field(description="来源名称，如 '数据结构PPT'")
    subject: str = Field(description="科目")
    knowledge_points: list[dict] = Field(description="知识点列表")
    relations: list[dict] = Field(description="关系边列表")


class MergeRequest(BaseModel):
    """综合融合请求"""
    sources: list[SourceItem] = Field(description="所有知识源，至少1个", min_length=1)


class MergeResponse(BaseModel):
    """综合融合响应"""
    subject: str = Field(description="综合科目")
    knowledge_points: list[KnowledgePoint] = Field(description="融合后的知识点")
    relations: list[Relation] = Field(description="融合后的关系边")
    source_count: int = Field(description="来源数量")
    merged_from: list[str] = Field(description="来源名称列表")
    raw: str | None = None


@router.post("/merge", response_model=MergeResponse)
async def merge_knowledge(req: MergeRequest):
    """多源知识融合"""
    # 构造给 LLM 的输入
    sources_text = ""
    for i, src in enumerate(req.sources, 1):
        kp_summary = "\n".join(
            f"    - {kp['id']}: {kp['title']} — {kp.get('description', '')[:60]}"
            for kp in src.knowledge_points
        )
        rel_summary = "\n".join(
            f"    - {r['source']} → {r['target']} ({r['type']})"
            for r in src.relations
        )
        sources_text += f"""
--- 来源{i}: {src.source_name}（{src.subject}，{src.source_type}）---
知识点:
{kp_summary}
关系:
{rel_summary}
"""

    user_prompt = f"""请将以下 {len(req.sources)} 个知识源合并为一个统一的知识体系：

{sources_text}

请去重、合并描述、保留完整依赖关系。"""

    try:
        raw = await chat(
            messages=[{"role": "user", "content": user_prompt}],
            system_prompt=MERGE_SYSTEM_PROMPT,
            temperature=0.2,
            max_tokens=4096,
            response_format={"type": "json_object"},
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM 融合失败: {str(e)}")

    # 解析
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        import re
        m = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', raw, re.DOTALL)
        if m:
            data = json.loads(m.group(1))
        else:
            raise HTTPException(status_code=502, detail=f"融合返回格式异常: {raw[:200]}")

    kps = [KnowledgePoint(**kp) for kp in data.get("knowledge_points", [])]
    rels = [Relation(**r) for r in data.get("relations", [])]

    return MergeResponse(
        subject=data.get("subject", "综合"),
        knowledge_points=kps,
        relations=rels,
        source_count=len(req.sources),
        merged_from=[s.source_name for s in req.sources],
        raw=raw,
    )


@router.post("/merge/demo")
async def merge_demo():
    """演示融合结果"""
    return MergeResponse(
        subject="数据结构",
        knowledge_points=[
            KnowledgePoint(id="k1", title="数据结构概述", description="数据组织与管理的方式", difficulty=1),
            KnowledgePoint(id="k2", title="线性表", description="线性结构，元素依次排列", difficulty=2),
            KnowledgePoint(id="k3", title="栈", description="后进先出（LIFO）", difficulty=2),
            KnowledgePoint(id="k4", title="队列", description="先进先出（FIFO）", difficulty=2),
            KnowledgePoint(id="k5", title="二叉树", description="每个节点最多两个子节点", difficulty=3),
            KnowledgePoint(id="k6", title="二叉搜索树", description="左<根<右的排序二叉树", difficulty=3),
            KnowledgePoint(id="k7", title="图的遍历", description="DFS深度优先/BFS广度优先", difficulty=3),
            KnowledgePoint(id="k8", title="排序算法", description="冒泡/选择/插入/快排/归并", difficulty=3),
            KnowledgePoint(id="k9", title="时间复杂度", description="算法效率度量，大O表示法", difficulty=2),
        ],
        relations=[
            Relation(source="k1", target="k2", type="composition"),
            Relation(source="k1", target="k3", type="composition"),
            Relation(source="k1", target="k4", type="composition"),
            Relation(source="k1", target="k5", type="composition"),
            Relation(source="k1", target="k7", type="composition"),
            Relation(source="k1", target="k8", type="composition"),
            Relation(source="k5", target="k6", type="prerequisite"),
            Relation(source="k2", target="k6", type="composition"),
            Relation(source="k9", target="k2", type="prerequisite"),
            Relation(source="k9", target="k8", type="prerequisite"),
        ],
        source_count=2,
        merged_from=["数据结构PPT", "期末重点笔记"],
    )
