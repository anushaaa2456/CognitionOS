from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), default="Student")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    preferences: Mapped["UserPreferencesModel | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )
    subjects: Mapped[list["Subject"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserPreferencesModel(Base):
    __tablename__ = "user_preferences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    daily_available_hours: Mapped[float] = mapped_column(Float, default=4.5)
    buffer_percent: Mapped[int] = mapped_column(Integer, default=15)
    preferred_block_minutes: Mapped[int] = mapped_column(Integer, default=60)
    freeze_next_24h: Mapped[bool] = mapped_column(Boolean, default=True)
    w_frequency: Mapped[float] = mapped_column(Float, default=0.30)
    w_marks: Mapped[float] = mapped_column(Float, default=0.25)
    w_recurrence: Mapped[float] = mapped_column(Float, default=0.25)
    w_syllabus: Mapped[float] = mapped_column(Float, default=0.20)
    tau_days: Mapped[float] = mapped_column(Float, default=7.0)
    coverage_floor: Mapped[float] = mapped_column(Float, default=0.12)

    user: Mapped[User] = relationship(back_populates="preferences")


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    code: Mapped[str] = mapped_column(String(32), default="SUBJ-101")
    subject_name: Mapped[str] = mapped_column(String(160), nullable=False)
    semester: Mapped[str] = mapped_column(String(64), default="Sem V")
    credits: Mapped[int] = mapped_column(Integer, default=4)
    color_hex: Mapped[str] = mapped_column(String(16), default="#3D5AFE")
    description: Mapped[str] = mapped_column(Text, default="")

    user: Mapped[User] = relationship(back_populates="subjects")
    exams: Mapped[list["Exam"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan"
    )
    topics: Mapped[list["SyllabusTopic"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan"
    )


class Exam(Base):
    __tablename__ = "exams"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    exam_name: Mapped[str] = mapped_column(String(160), nullable=False)
    exam_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    exam_type: Mapped[str] = mapped_column(String(40), default="End-Semester")
    total_marks: Mapped[int] = mapped_column(Integer, default=100)
    weight_percent: Mapped[int] = mapped_column(Integer, default=50)

    subject: Mapped[Subject] = relationship(back_populates="exams")
    topic_scopes: Mapped[list["ExamTopicScope"]] = relationship(
        back_populates="exam", cascade="all, delete-orphan"
    )


class SyllabusTopic(Base):
    __tablename__ = "syllabus_topics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    parent_topic_id: Mapped[str | None] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="SET NULL"), nullable=True
    )
    unit_name: Mapped[str] = mapped_column(String(120), default="Unit 1")
    topic_name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    estimated_difficulty: Mapped[int] = mapped_column(Integer, default=3)
    estimated_hours: Mapped[float] = mapped_column(Float, default=2.5)
    syllabus_relevance: Mapped[float] = mapped_column(Float, default=0.85)
    coverage_status: Mapped[str] = mapped_column(String(24), default="missing")
    summary_notes: Mapped[list[dict]] = mapped_column(JSON, default=list)

    subject: Mapped[Subject] = relationship(back_populates="topics")


class TopicPrerequisite(Base):
    __tablename__ = "topic_prerequisites"
    __table_args__ = (
        UniqueConstraint("topic_id", "prerequisite_topic_id", name="uq_topic_prereq"),
        CheckConstraint("topic_id != prerequisite_topic_id", name="ck_no_self_prereq"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), index=True, nullable=False
    )
    prerequisite_topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), index=True, nullable=False
    )


class ExamTopicScope(Base):
    __tablename__ = "exam_topic_scopes"
    __table_args__ = (UniqueConstraint("exam_id", "topic_id", name="uq_exam_topic_scope"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    exam_id: Mapped[str] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"), index=True, nullable=False
    )
    topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), index=True, nullable=False
    )

    exam: Mapped[Exam] = relationship(back_populates="topic_scopes")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), default="pending")
    extraction_quality_percent: Mapped[int] = mapped_column(Integer, default=0)
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    pages: Mapped[list["DocumentPage"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    topic_mappings: Mapped[list["DocumentTopicMapping"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentPage(Base):
    __tablename__ = "document_pages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    extraction_method: Mapped[str] = mapped_column(String(32), default="pymupdf")

    document: Mapped[Document] = relationship(back_populates="pages")


class DocumentTopicMapping(Base):
    __tablename__ = "document_topic_mappings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), index=True, nullable=False
    )
    page_reference: Mapped[str] = mapped_column(String(64), default="pp. 1")
    mapping_confidence: Mapped[float] = mapped_column(Float, default=0.8)
    user_verified: Mapped[bool] = mapped_column(Boolean, default=False)

    document: Mapped[Document] = relationship(back_populates="topic_mappings")


class QuestionPaper(Base):
    __tablename__ = "question_papers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_id: Mapped[str | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    examination_year: Mapped[int] = mapped_column(Integer, nullable=False)
    total_marks: Mapped[int] = mapped_column(Integer, default=100)
    total_available_marks: Mapped[int] = mapped_column(Integer, default=120)

    questions: Mapped[list["Question"]] = relationship(
        back_populates="paper", cascade="all, delete-orphan"
    )


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    paper_id: Mapped[str | None] = mapped_column(
        ForeignKey("question_papers.id", ondelete="CASCADE"), index=True, nullable=True
    )
    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(32), default="pyq")
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    marks: Mapped[int] = mapped_column(Integer, default=10)
    question_format: Mapped[str] = mapped_column(String(40), default="Numerical")
    cognitive_type: Mapped[str] = mapped_column(String(32), default="application")
    difficulty: Mapped[int] = mapped_column(Integer, default=3)
    options: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    correct_option_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hint: Mapped[str | None] = mapped_column(Text, nullable=True)
    solution_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_citation: Mapped[str | None] = mapped_column(String(255), nullable=True)

    paper: Mapped[QuestionPaper | None] = relationship(back_populates="questions")
    topic_mappings: Mapped[list["QuestionTopicMapping"]] = relationship(
        back_populates="question", cascade="all, delete-orphan"
    )


class QuestionTopicMapping(Base):
    __tablename__ = "question_topic_mappings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    question_id: Mapped[str] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), index=True, nullable=False
    )
    marks_share: Mapped[float] = mapped_column(Float, default=10.0)
    mapping_confidence: Mapped[float] = mapped_column(Float, default=0.85)
    user_verified: Mapped[bool] = mapped_column(Boolean, default=False)

    question: Mapped[Question] = relationship(back_populates="topic_mappings")


class PyqTopicAnalytics(Base):
    __tablename__ = "pyq_topic_analytics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    question_count: Mapped[int] = mapped_column(Integer, default=0)
    marks_total: Mapped[float] = mapped_column(Float, default=0.0)
    papers_appeared_in: Mapped[int] = mapped_column(Integer, default=0)
    calculated_priority: Mapped[float] = mapped_column(Float, default=0.0)
    evidence_confidence: Mapped[str] = mapped_column(String(24), default="Limited")


class Assessment(Base):
    __tablename__ = "assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    assessment_type: Mapped[str] = mapped_column(String(40), default="diagnostic")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    items: Mapped[list["AssessmentQuestion"]] = relationship(
        back_populates="assessment", cascade="all, delete-orphan"
    )


class AssessmentQuestion(Base):
    __tablename__ = "assessment_questions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    assessment_id: Mapped[str] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"), index=True, nullable=False
    )
    question_id: Mapped[str] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), nullable=False
    )
    difficulty: Mapped[int] = mapped_column(Integer, default=3)

    assessment: Mapped[Assessment] = relationship(back_populates="items")


class LearnerResponse(Base):
    __tablename__ = "learner_responses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    assessment_question_id: Mapped[str] = mapped_column(
        ForeignKey("assessment_questions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), index=True, nullable=False
    )
    cognitive_type: Mapped[str] = mapped_column(String(32), default="application")
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    response_time_seconds: Mapped[float] = mapped_column(Float, default=30.0)
    confidence_rating: Mapped[float] = mapped_column(Float, default=75.0)
    hints_used: Mapped[int] = mapped_column(Integer, default=0)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class LearnerTopicState(Base):
    __tablename__ = "learner_topic_states"
    __table_args__ = (UniqueConstraint("user_id", "topic_id", name="uq_learner_topic"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), index=True, nullable=False
    )
    estimated_proficiency: Mapped[float] = mapped_column(Float, default=0.30)
    estimated_retention: Mapped[float] = mapped_column(Float, default=0.80)
    confidence_calibration: Mapped[float] = mapped_column(Float, default=0.0)
    definition_correct: Mapped[int] = mapped_column(Integer, default=0)
    definition_total: Mapped[int] = mapped_column(Integer, default=0)
    application_correct: Mapped[int] = mapped_column(Integer, default=0)
    application_total: Mapped[int] = mapped_column(Integer, default=0)
    evidence_source: Mapped[str] = mapped_column(String(24), default="self_reported")
    evidence_count: Mapped[int] = mapped_column(Integer, default=0)
    days_since_last_practice: Mapped[int] = mapped_column(Integer, default=0)
    hours_completed: Mapped[float] = mapped_column(Float, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class StudyPlan(Base):
    __tablename__ = "study_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(24), default="active")
    total_required_hours: Mapped[float] = mapped_column(Float, default=0.0)
    usable_capacity_hours: Mapped[float] = mapped_column(Float, default=0.0)
    buffer_hours_reserved: Mapped[float] = mapped_column(Float, default=0.0)
    shortfall_hours: Mapped[float] = mapped_column(Float, default=0.0)
    replan_summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    sessions: Mapped[list["StudySession"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan"
    )


class StudySession(Base):
    __tablename__ = "study_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    plan_id: Mapped[str] = mapped_column(
        ForeignKey("study_plans.id", ondelete="CASCADE"), index=True, nullable=False
    )
    topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), index=True, nullable=False
    )
    day_offset: Mapped[int] = mapped_column(Integer, default=0)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    activity_type: Mapped[str] = mapped_column(String(32), default="concept_study")
    completion_status: Mapped[str] = mapped_column(String(24), default="scheduled")
    actual_minutes_spent: Mapped[int] = mapped_column(Integer, default=0)
    frozen: Mapped[bool] = mapped_column(Boolean, default=False)
    linked_resource_ref: Mapped[str] = mapped_column(String(255), default="")
    plan_reason: Mapped[str] = mapped_column(Text, default="")
    priority_score_at_scheduling: Mapped[float] = mapped_column(Float, default=0.0)

    plan: Mapped[StudyPlan] = relationship(back_populates="sessions")


class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), index=True, nullable=False
    )
    recommendation_type: Mapped[str] = mapped_column(String(32), default="next_activity")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
