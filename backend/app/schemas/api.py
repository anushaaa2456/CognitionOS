from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(default="Student", min_length=1, max_length=120)


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    created_at: datetime


class PreferencesUpdate(BaseModel):
    daily_available_hours: float | None = Field(default=None, ge=0.5, le=16.0)
    buffer_percent: int | None = Field(default=None, ge=0, le=50)
    preferred_block_minutes: int | None = Field(default=None, ge=30, le=180)
    freeze_next_24h: bool | None = None
    w_frequency: float | None = Field(default=None, ge=0.0, le=1.0)
    w_marks: float | None = Field(default=None, ge=0.0, le=1.0)
    w_recurrence: float | None = Field(default=None, ge=0.0, le=1.0)
    w_syllabus: float | None = Field(default=None, ge=0.0, le=1.0)
    tau_days: float | None = Field(default=None, ge=1.0, le=60.0)
    coverage_floor: float | None = Field(default=None, ge=0.0, le=0.5)


class SubjectCreate(BaseModel):
    code: str = Field(default="SUBJ-101", max_length=32)
    subject_name: str = Field(..., min_length=2, max_length=160)
    semester: str = Field(default="Sem V", max_length=64)
    credits: int = Field(default=4, ge=1, le=12)
    color_hex: str = Field(default="#3D5AFE", max_length=16)
    description: str = ""


class SubjectOut(BaseModel):
    id: str
    code: str
    subject_name: str
    semester: str
    credits: int
    color_hex: str
    description: str


class ExamCreate(BaseModel):
    subject_id: str
    exam_name: str = Field(..., min_length=2, max_length=160)
    exam_date: datetime
    exam_type: Literal["End-Semester", "Midterm", "Quiz"] = "End-Semester"
    total_marks: int = Field(default=100, ge=1, le=500)
    weight_percent: int = Field(default=50, ge=1, le=100)
    scoped_topic_ids: list[str] = Field(default_factory=list)


class ExamOut(BaseModel):
    id: str
    subject_id: str
    exam_name: str
    exam_date: datetime
    exam_type: str
    total_marks: int
    weight_percent: int
    scoped_topic_ids: list[str]


class TopicCreate(BaseModel):
    subject_id: str
    parent_topic_id: str | None = None
    unit_name: str = "Unit 1"
    topic_name: str = Field(..., min_length=2, max_length=200)
    description: str = ""
    estimated_difficulty: int = Field(default=3, ge=1, le=5)
    estimated_hours: float = Field(default=2.5, ge=0.5, le=40.0)
    syllabus_relevance: float = Field(default=0.85, ge=0.0, le=1.0)
    prerequisite_ids: list[str] = Field(default_factory=list)
    initial_proficiency: float = Field(default=0.30, ge=0.0, le=1.0)


class TopicOut(BaseModel):
    id: str
    subject_id: str
    unit_name: str
    topic_name: str
    description: str
    estimated_difficulty: int
    estimated_hours: float
    syllabus_relevance: float
    coverage_status: str
    prerequisite_ids: list[str]


class DocumentOut(BaseModel):
    id: str
    subject_id: str
    file_name: str
    file_type: str
    processing_status: str
    extraction_quality_percent: int
    page_count: int
    uploaded_at: datetime


class MappingConfirmationItem(BaseModel):
    topic_id: str
    reassigned_topic_id: str | None = None


class ConfirmDocumentMappingsRequest(BaseModel):
    confirmations: list[MappingConfirmationItem]


class ConfirmQuestionMappingRequest(BaseModel):
    old_topic_id: str
    new_topic_id: str | None = None


class PyqTopicStatOut(BaseModel):
    topic_id: str
    topic_name: str
    question_count: int
    marks_total: float
    papers_appeared_in: int
    total_papers: int
    historical_marks_share: int
    pyq_priority: float
    overall_priority: float
    evidence_confidence: str
    low_confidence_mappings: int


class AssessmentCreate(BaseModel):
    subject_id: str
    assessment_type: Literal["diagnostic", "application_drill", "retention_check"] = "diagnostic"
    topic_id: str | None = None
    question_ids: list[str] = Field(default_factory=list)


class AssessmentResponseCreate(BaseModel):
    assessment_question_id: str
    is_correct: bool
    response_time_seconds: float = Field(default=30.0, ge=0.5, le=3600.0)
    confidence_rating: float = Field(default=75.0, ge=0.0, le=100.0)
    hints_used: int = Field(default=0, ge=0, le=10)
    attempt_number: int = Field(default=1, ge=1, le=20)


class StudyPlanOut(BaseModel):
    id: str
    version: int
    status: str
    total_required_hours: float
    usable_capacity_hours: float
    buffer_hours_reserved: float
    shortfall_hours: float
    replan_summary: str
    sessions: list[dict]


class SessionCompleteRequest(BaseModel):
    actual_minutes_spent: int = Field(default=60, ge=5, le=480)


class RagChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class RagAskRequest(BaseModel):
    subject_id: str
    question: str = Field(..., min_length=2, max_length=2000)
    topic_id: str | None = None
    allow_web_fallback: bool = True
    chat_history: list[RagChatTurn] = Field(default_factory=list)


class RagCitationOut(BaseModel):
    kind: Literal["uploaded_note", "web_result"]
    label: str
    snippet: str
    score: float | None = None
    url: str | None = None


class RagAskResponse(BaseModel):
    answer: str
    provenance: Literal["uploaded_source", "web_fallback", "hybrid_notes_and_web", "ai_explanation"]
    citations: list[RagCitationOut]
    used_web_fallback: bool
    llm_provider: str
    trace_steps: list[str]
    indexed_chunk_count: int


class RagReindexRequest(BaseModel):
    subject_id: str


class RagStatusResponse(BaseModel):
    chroma_ready: bool
    indexed_chunk_count: int
    llm_provider: str
    llm_model: str
    llm_configured: bool
    tavily_configured: bool
