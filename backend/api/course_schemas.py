"""课程数据底座的请求/响应模型（OpenAPI 文档也会用到）。"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from .models import Question

DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


class CourseCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    subject: str = ""
    exam_date: str = ""


class CourseOut(BaseModel):
    id: str
    title: str
    subject: str
    exam_date: str
    created_at: str
    updated_at: str
    material_count: int = 0
    knowledge_count: int = 0
    question_count: int = 0


class MaterialOut(BaseModel):
    id: str
    course_id: str
    filename: str
    format: str
    char_count: int
    status: str
    error: str = ""
    created_at: str
    segment_count: int = 0
    meta_json: str = "{}"


class IngestResult(BaseModel):
    material: MaterialOut
    created: int
    merged: int
    relations: int
    chunks_total: int
    chunks_processed: int
    truncated: bool = False
    warnings: list[str] = Field(default_factory=list)


class SourceRef(BaseModel):
    material_id: str
    material_name: str
    segment_id: int
    location_label: str
    excerpt: str
    source_hint: str = ""


class KnowledgePointOut(BaseModel):
    id: str
    title: str
    description: str
    difficulty: int
    created_at: str
    updated_at: str
    sources: list[SourceRef] = Field(default_factory=list)


class RelationOut(BaseModel):
    source: str
    target: str
    type: str


class KnowledgeOut(BaseModel):
    course_id: str
    knowledge_points: list[KnowledgePointOut]
    relations: list[RelationOut]


class QuestionInput(BaseModel):
    id: Optional[str] = None
    knowledge_point_id: Optional[str] = None
    type: Literal["choice", "fill", "short", "essay"] = "choice"
    question: str = Field(min_length=1)
    options: Optional[list[str]] = None
    answer: str = Field(min_length=1)
    explanation: Optional[str] = None
    difficulty: int = Field(default=3, ge=1, le=5)


class QuestionBatch(BaseModel):
    questions: list[QuestionInput] = Field(min_length=1)


class QuestionOut(BaseModel):
    id: str
    course_id: str
    knowledge_point_id: Optional[str] = None
    type: str
    question: str
    options: Optional[list[str]] = None
    answer: str
    explanation: Optional[str] = None
    difficulty: int
    created_at: str


class AnswerInput(BaseModel):
    question_id: str
    response: str = ""
    self_result: Optional[Literal["correct", "incorrect"]] = None
    answered_at: Optional[str] = None
    client_event_id: Optional[str] = None


class AnswerBatch(BaseModel):
    answers: list[AnswerInput] = Field(min_length=1)


class MasteryPointOut(BaseModel):
    kp_id: str
    title: str
    level: Literal["insufficient", "unmastered", "fuzzy", "mastered"]
    label: str
    source: Literal["auto", "manual"]
    rule: str
    computed_level: str
    answer_count: int
    correct_count: int
    error_count: int
    consecutive_correct: int
    last_answered_at: Optional[str] = None
    override_reason: Optional[str] = None
    recent: list[dict] = Field(default_factory=list)


class AnswerResult(BaseModel):
    event_id: str
    created: bool
    question_id: str
    kp_id: str
    result: Literal["correct", "incorrect"]
    method: str
    mastery: MasteryPointOut


class ProfileSummary(BaseModel):
    total: int
    mastered: int
    fuzzy: int
    unmastered: int
    insufficient: int
    answered_points: int


class WeakPoint(BaseModel):
    kp_id: str
    title: str
    level: str
    label: str
    last_answered_at: Optional[str] = None


class ProfileOut(BaseModel):
    course_id: str
    generated_at: str
    summary: ProfileSummary
    weak_points: list[WeakPoint]
    points: list[MasteryPointOut]


class OverrideRequest(BaseModel):
    level: Literal["insufficient", "unmastered", "fuzzy", "mastered"]
    reason: str = ""


class PlanTaskInput(BaseModel):
    id: Optional[str] = None
    kp_id: Optional[str] = None
    task_date: str = Field(pattern=DATE_PATTERN)
    title: str = ""
    status: Literal["pending", "done", "skipped"] = "pending"


class PlanTaskBatch(BaseModel):
    tasks: list[PlanTaskInput] = Field(min_length=1)
    manual: bool = False


class PlanTaskUpdate(BaseModel):
    task_date: Optional[str] = Field(default=None, pattern=DATE_PATTERN)
    title: Optional[str] = None
    status: Optional[Literal["pending", "done", "skipped"]] = None
    kp_id: Optional[str] = None


class PlanTaskOut(BaseModel):
    id: str
    course_id: str
    kp_id: Optional[str] = None
    task_date: str
    title: str
    status: str
    manual: int
    updated_at: str


class PlanBatchResult(BaseModel):
    created: int
    updated: int
    skipped: int
    tasks: list[Optional[PlanTaskOut]]


class CourseExerciseRequest(BaseModel):
    types: list[str] = Field(default_factory=lambda: ["choice"])
    difficulty: str = "mixed"
    count: int = Field(default=5, ge=1, le=30)
    focus: Literal["auto", "all"] = "auto"


class CourseExerciseResponse(BaseModel):
    subject: str
    questions: list[Question]
    type_stats: dict[str, int] = Field(default_factory=dict)
    allocation: dict[str, int] = Field(default_factory=dict)
    weak_points: list[str] = Field(default_factory=list)
    saved: int = 0
