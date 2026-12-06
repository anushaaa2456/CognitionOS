"""Initial CognitionOS relational schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-29
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"])

    op.create_table(
        "user_preferences",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("daily_available_hours", sa.Float(), nullable=False),
        sa.Column("buffer_percent", sa.Integer(), nullable=False),
        sa.Column("preferred_block_minutes", sa.Integer(), nullable=False),
        sa.Column("freeze_next_24h", sa.Boolean(), nullable=False),
        sa.Column("w_frequency", sa.Float(), nullable=False),
        sa.Column("w_marks", sa.Float(), nullable=False),
        sa.Column("w_recurrence", sa.Float(), nullable=False),
        sa.Column("w_syllabus", sa.Float(), nullable=False),
        sa.Column("tau_days", sa.Float(), nullable=False),
        sa.Column("coverage_floor", sa.Float(), nullable=False),
    )

    op.create_table(
        "subjects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("subject_name", sa.String(160), nullable=False),
        sa.Column("semester", sa.String(64), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False),
        sa.Column("color_hex", sa.String(16), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
    )

    op.create_table(
        "exams",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("subject_id", sa.String(36), sa.ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("exam_name", sa.String(160), nullable=False),
        sa.Column("exam_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("exam_type", sa.String(40), nullable=False),
        sa.Column("total_marks", sa.Integer(), nullable=False),
        sa.Column("weight_percent", sa.Integer(), nullable=False),
    )

    op.create_table(
        "syllabus_topics",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("subject_id", sa.String(36), sa.ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_topic_id", sa.String(36), sa.ForeignKey("syllabus_topics.id", ondelete="SET NULL"), nullable=True),
        sa.Column("unit_name", sa.String(120), nullable=False),
        sa.Column("topic_name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("estimated_difficulty", sa.Integer(), nullable=False),
        sa.Column("estimated_hours", sa.Float(), nullable=False),
        sa.Column("syllabus_relevance", sa.Float(), nullable=False),
        sa.Column("coverage_status", sa.String(24), nullable=False),
        sa.Column("summary_notes", sa.JSON(), nullable=False),
    )

    op.create_table(
        "topic_prerequisites",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("topic_id", sa.String(36), sa.ForeignKey("syllabus_topics.id", ondelete="CASCADE"), nullable=False),
        sa.Column("prerequisite_topic_id", sa.String(36), sa.ForeignKey("syllabus_topics.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("topic_id", "prerequisite_topic_id", name="uq_topic_prereq"),
        sa.CheckConstraint("topic_id != prerequisite_topic_id", name="ck_no_self_prereq"),
    )

    op.create_table(
        "exam_topic_scopes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("exam_id", sa.String(36), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic_id", sa.String(36), sa.ForeignKey("syllabus_topics.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("exam_id", "topic_id", name="uq_exam_topic_scope"),
    )

    op.create_table(
        "documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("subject_id", sa.String(36), sa.ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("file_type", sa.String(32), nullable=False),
        sa.Column("storage_path", sa.String(500), nullable=False),
        sa.Column("processing_status", sa.String(32), nullable=False),
        sa.Column("extraction_quality_percent", sa.Integer(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "document_pages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("extraction_method", sa.String(32), nullable=False),
    )

    op.create_table(
        "document_topic_mappings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic_id", sa.String(36), sa.ForeignKey("syllabus_topics.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_reference", sa.String(64), nullable=False),
        sa.Column("mapping_confidence", sa.Float(), nullable=False),
        sa.Column("user_verified", sa.Boolean(), nullable=False),
    )

    op.create_table(
        "question_papers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("subject_id", sa.String(36), sa.ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("examination_year", sa.Integer(), nullable=False),
        sa.Column("total_marks", sa.Integer(), nullable=False),
        sa.Column("total_available_marks", sa.Integer(), nullable=False),
    )

    op.create_table(
        "questions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("paper_id", sa.String(36), sa.ForeignKey("question_papers.id", ondelete="CASCADE"), nullable=True),
        sa.Column("subject_id", sa.String(36), sa.ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("marks", sa.Integer(), nullable=False),
        sa.Column("question_format", sa.String(40), nullable=False),
        sa.Column("cognitive_type", sa.String(32), nullable=False),
        sa.Column("difficulty", sa.Integer(), nullable=False),
        sa.Column("options", sa.JSON(), nullable=True),
        sa.Column("correct_option_index", sa.Integer(), nullable=True),
        sa.Column("hint", sa.Text(), nullable=True),
        sa.Column("solution_explanation", sa.Text(), nullable=True),
        sa.Column("source_citation", sa.String(255), nullable=True),
    )

    op.create_table(
        "question_topic_mappings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("question_id", sa.String(36), sa.ForeignKey("questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic_id", sa.String(36), sa.ForeignKey("syllabus_topics.id", ondelete="CASCADE"), nullable=False),
        sa.Column("marks_share", sa.Float(), nullable=False),
        sa.Column("mapping_confidence", sa.Float(), nullable=False),
        sa.Column("user_verified", sa.Boolean(), nullable=False),
    )

    op.create_table(
        "pyq_topic_analytics",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("topic_id", sa.String(36), sa.ForeignKey("syllabus_topics.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("question_count", sa.Integer(), nullable=False),
        sa.Column("marks_total", sa.Float(), nullable=False),
        sa.Column("papers_appeared_in", sa.Integer(), nullable=False),
        sa.Column("calculated_priority", sa.Float(), nullable=False),
        sa.Column("evidence_confidence", sa.String(24), nullable=False),
    )

    op.create_table(
        "assessments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subject_id", sa.String(36), sa.ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assessment_type", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "assessment_questions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("assessment_id", sa.String(36), sa.ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.String(36), sa.ForeignKey("questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("difficulty", sa.Integer(), nullable=False),
    )

    op.create_table(
        "learner_responses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("assessment_question_id", sa.String(36), sa.ForeignKey("assessment_questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic_id", sa.String(36), sa.ForeignKey("syllabus_topics.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cognitive_type", sa.String(32), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("response_time_seconds", sa.Float(), nullable=False),
        sa.Column("confidence_rating", sa.Float(), nullable=False),
        sa.Column("hints_used", sa.Integer(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "learner_topic_states",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic_id", sa.String(36), sa.ForeignKey("syllabus_topics.id", ondelete="CASCADE"), nullable=False),
        sa.Column("estimated_proficiency", sa.Float(), nullable=False),
        sa.Column("estimated_retention", sa.Float(), nullable=False),
        sa.Column("confidence_calibration", sa.Float(), nullable=False),
        sa.Column("definition_correct", sa.Integer(), nullable=False),
        sa.Column("definition_total", sa.Integer(), nullable=False),
        sa.Column("application_correct", sa.Integer(), nullable=False),
        sa.Column("application_total", sa.Integer(), nullable=False),
        sa.Column("evidence_source", sa.String(24), nullable=False),
        sa.Column("evidence_count", sa.Integer(), nullable=False),
        sa.Column("days_since_last_practice", sa.Integer(), nullable=False),
        sa.Column("hours_completed", sa.Float(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "topic_id", name="uq_learner_topic"),
    )

    op.create_table(
        "study_plans",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("total_required_hours", sa.Float(), nullable=False),
        sa.Column("usable_capacity_hours", sa.Float(), nullable=False),
        sa.Column("buffer_hours_reserved", sa.Float(), nullable=False),
        sa.Column("shortfall_hours", sa.Float(), nullable=False),
        sa.Column("replan_summary", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "study_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("study_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic_id", sa.String(36), sa.ForeignKey("syllabus_topics.id", ondelete="CASCADE"), nullable=False),
        sa.Column("day_offset", sa.Integer(), nullable=False),
        sa.Column("scheduled_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scheduled_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activity_type", sa.String(32), nullable=False),
        sa.Column("completion_status", sa.String(24), nullable=False),
        sa.Column("actual_minutes_spent", sa.Integer(), nullable=False),
        sa.Column("frozen", sa.Boolean(), nullable=False),
        sa.Column("linked_resource_ref", sa.String(255), nullable=False),
        sa.Column("plan_reason", sa.Text(), nullable=False),
        sa.Column("priority_score_at_scheduling", sa.Float(), nullable=False),
    )

    op.create_table(
        "recommendations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic_id", sa.String(36), sa.ForeignKey("syllabus_topics.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recommendation_type", sa.String(32), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    for table in (
        "recommendations",
        "study_sessions",
        "study_plans",
        "learner_topic_states",
        "learner_responses",
        "assessment_questions",
        "assessments",
        "pyq_topic_analytics",
        "question_topic_mappings",
        "questions",
        "question_papers",
        "document_topic_mappings",
        "document_pages",
        "documents",
        "exam_topic_scopes",
        "topic_prerequisites",
        "syllabus_topics",
        "exams",
        "subjects",
        "user_preferences",
        "users",
    ):
        op.drop_table(table)
