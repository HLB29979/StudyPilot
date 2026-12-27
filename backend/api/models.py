"""Pydantic models for StudyPilot API"""

from __future__ import annotations
from typing import List, Optional
from pydantic import BaseModel, Field


class Relation(BaseModel):
    """知识图谱中的关系边"""
    source: str = Field(description="源知识点ID")
    target: str = Field(description="目标知识点ID")
    type: str = Field(default="prerequisite", description="关系类型: prerequisite/composition/error")


class KnowledgePoint(BaseModel):
    """单个知识点"""
    id: str = Field(description="唯一标识，如 'k1'")
    title: str = Field(description="知识点名称")
    description: str = Field(description="知识点简述")
    difficulty: int = Field(default=3, ge=1, le=5, description="难度 1-5")
    source: Optional[str] = Field(default=None, description="来源位置，如 '第3页'")
    source_quote: Optional[str] = Field(default=None, description="支持该知识点的一小段原文")


class ExtractRequest(BaseModel):
    """知识点提取请求"""
    text: str = Field(description="原始文本内容（PPT/笔记）")
    subject: Optional[str] = Field(default=None, description="科目名称，留空让AI推断")


class ExtractResponse(BaseModel):
    """知识点提取响应"""
    subject: str = Field(description="科目名称")
    knowledge_points: List[KnowledgePoint] = Field(description="知识点列表")
    relations: List[Relation] = Field(default=[], description="知识图谱边关系")
    raw: Optional[str] = Field(default=None, description="AI原始回复（调试用）")


class ChatRequest(BaseModel):
    """通用对话请求"""
    messages: List[dict] = Field(description="消息列表 [{'role': 'user', 'content': '...'}]")
    system_prompt: Optional[str] = Field(default=None)


class ChatResponse(BaseModel):
    content: str


# ===== 题目生成 =====

class Question(BaseModel):
    """单个题目"""
    id: str = Field(description="题号，如 'q1'")
    type: str = Field(description="题型: choice/fill/short/essay")
    question: str = Field(description="题目内容")
    options: Optional[list[str]] = Field(default=None, description="选择题选项")
    answer: str = Field(description="参考答案/正确答案")
    explanation: Optional[str] = Field(default=None, description="解析")
    difficulty: int = Field(default=3, ge=1, le=5, description="难度")
    knowledge_point_id: Optional[str] = Field(
        default=None, description="关联的课程知识点 ID，用于累计掌握度"
    )


class ExerciseRequest(BaseModel):
    """题目生成请求"""
    subject: str = Field(description="科目")
    knowledge_points: list[dict] = Field(description="知识点列表")
    relations: Optional[list[dict]] = Field(default=[], description="关系列表")
    types: list[str] = Field(description="题型列表: choice/fill/short/essay")
    difficulty: str = Field(default="mixed", description="难度: easy/medium/hard/mixed")
    count: int = Field(default=5, ge=1, le=30, description="题目数量")
    weak_points: list[str] = Field(default=[], description="薄弱知识点 ID 或名称，优先出题")
    allocation: dict[str, int] = Field(
        default={}, description="按知识点 ID/名称指定题量，用于自适应出题"
    )


class ExerciseResponse(BaseModel):
    """题目生成响应"""
    subject: str
    questions: list[Question]
    type_stats: dict = Field(default={}, description="各题型数量统计")
    unlinked: int = Field(default=0, description="未关联到知识点的题目数")


# ===== 复习计划 =====

class PlanDay(BaseModel):
    """单日复习计划"""
    day: int = Field(description="第几天")
    date: str = Field(description="日期")
    title: str = Field(description="当日主题")
    knowledge_points: list[str] = Field(description="当天复习的知识点列表")
    exercises: list[str] = Field(default=[], description="当天练习的题目（简写）")
    duration: str = Field(default="", description="建议用时")


class StudyPlanRequest(BaseModel):
    """复习计划生成请求"""
    subject: str = Field(description="科目")
    knowledge_points: list[dict] = Field(description="知识点列表")
    relations: list[dict] = Field(default=[], description="关系列表")
    exam_date: str = Field(description="考试日期，如 2026-08-15")
    exercises: list[dict] = Field(default=[], description="可选：练习题列表，用于关联到每日计划")
    depth: str = Field(default="normal", description="复习深度: light/normal/intensive")


class StudyPlanResponse(BaseModel):
    """复习计划生成响应"""
    subject: str
    exam_date: str
    plan_days: list[PlanDay]
    total_days: int = Field(description="总复习天数")
    summary: str = Field(default="", description="复习建议")
