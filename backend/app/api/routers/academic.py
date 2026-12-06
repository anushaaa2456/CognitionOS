from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.security import get_current_user
from app.db.session import get_db
from app.engines.llm_extractor import generate_source_grounded_study_aid
from app.engines.vector_store import delete_user_vectors
from app.models.entities import (
    Document,
    DocumentPage,
    DocumentTopicMapping,
    Exam,
    ExamTopicScope,
    LearnerTopicState,
    Subject,
    SyllabusTopic,
    TopicPrerequisite,
    User,
)
from app.schemas.api import ExamCreate, ExamOut, SubjectCreate, SubjectOut, TopicCreate, TopicOut
from app.services.workspace_service import (
    regenerate_study_plan,
    require_owned_subject,
    require_owned_topic,
    seed_demo_workspace,
)

router = APIRouter(tags=["academic"])


class ExamDaysUpdate(BaseModel):
    days_until: int = Field(..., ge=0, le=90)


@router.post("/subjects", response_model=SubjectOut, status_code=status.HTTP_201_CREATED)
def create_subject(
    payload: SubjectCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    subj = Subject(user_id=current_user.id, **payload.model_dump())
    db.add(subj)
    db.commit()
    db.refresh(subj)
    return SubjectOut(
        id=subj.id,
        code=subj.code,
        subject_name=subj.subject_name,
        semester=subj.semester,
        credits=subj.credits,
        color_hex=subj.color_hex,
        description=subj.description,
    )


@router.get("/subjects", response_model=list[SubjectOut])
def list_subjects(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    rows = db.scalars(select(Subject).where(Subject.user_id == current_user.id)).all()
    return [
        SubjectOut(
            id=s.id,
            code=s.code,
            subject_name=s.subject_name,
            semester=s.semester,
            credits=s.credits,
            color_hex=s.color_hex,
            description=s.description,
        )
        for s in rows
    ]


@router.post("/exams", response_model=ExamOut, status_code=status.HTTP_201_CREATED)
def create_exam(
    payload: ExamCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    require_owned_subject(db, current_user.id, payload.subject_id)
    exam = Exam(
        subject_id=payload.subject_id,
        exam_name=payload.exam_name,
        exam_date=payload.exam_date,
        exam_type=payload.exam_type,
        total_marks=payload.total_marks,
        weight_percent=payload.weight_percent,
    )
    db.add(exam)
    db.flush()

    for tid in payload.scoped_topic_ids:
        require_owned_topic(db, current_user.id, tid)
        db.add(ExamTopicScope(exam_id=exam.id, topic_id=tid))

    db.commit()
    return ExamOut(
        id=exam.id,
        subject_id=exam.subject_id,
        exam_name=exam.exam_name,
        exam_date=exam.exam_date,
        exam_type=exam.exam_type,
        total_marks=exam.total_marks,
        weight_percent=exam.weight_percent,
        scoped_topic_ids=payload.scoped_topic_ids,
    )


@router.get("/exams", response_model=list[ExamOut])
def list_exams(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    subjects = db.scalars(select(Subject.id).where(Subject.user_id == current_user.id)).all()
    if not subjects:
        return []
    exams = db.scalars(
        select(Exam).options(selectinload(Exam.topic_scopes)).where(Exam.subject_id.in_(subjects))
    ).all()
    return [
        ExamOut(
            id=e.id,
            subject_id=e.subject_id,
            exam_name=e.exam_name,
            exam_date=e.exam_date,
            exam_type=e.exam_type,
            total_marks=e.total_marks,
            weight_percent=e.weight_percent,
            scoped_topic_ids=[sc.topic_id for sc in e.topic_scopes],
        )
        for e in exams
    ]


@router.post("/syllabus/topics", response_model=TopicOut, status_code=status.HTTP_201_CREATED)
def create_syllabus_topic(
    payload: TopicCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    require_owned_subject(db, current_user.id, payload.subject_id)
    topic = SyllabusTopic(
        subject_id=payload.subject_id,
        parent_topic_id=payload.parent_topic_id,
        unit_name=payload.unit_name,
        topic_name=payload.topic_name,
        description=payload.description,
        estimated_difficulty=payload.estimated_difficulty,
        estimated_hours=payload.estimated_hours,
        syllabus_relevance=payload.syllabus_relevance,
    )
    db.add(topic)
    db.flush()

    for pid in payload.prerequisite_ids:
        require_owned_topic(db, current_user.id, pid)
        db.add(TopicPrerequisite(topic_id=topic.id, prerequisite_topic_id=pid))

    db.add(
        LearnerTopicState(
            user_id=current_user.id,
            topic_id=topic.id,
            estimated_proficiency=payload.initial_proficiency,
            evidence_source="self_reported",
            evidence_count=0,
        )
    )
    db.commit()
    return TopicOut(
        id=topic.id,
        subject_id=topic.subject_id,
        unit_name=topic.unit_name,
        topic_name=topic.topic_name,
        description=topic.description,
        estimated_difficulty=topic.estimated_difficulty,
        estimated_hours=topic.estimated_hours,
        syllabus_relevance=topic.syllabus_relevance,
        coverage_status=topic.coverage_status,
        prerequisite_ids=payload.prerequisite_ids,
    )


@router.get("/syllabus/topics", response_model=list[TopicOut])
def list_syllabus_topics(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    subject_id: str | None = None,
):
    if subject_id:
        require_owned_subject(db, current_user.id, subject_id)
        topics = db.scalars(
            select(SyllabusTopic).where(SyllabusTopic.subject_id == subject_id)
        ).all()
    else:
        subj_ids = db.scalars(select(Subject.id).where(Subject.user_id == current_user.id)).all()
        topics = (
            db.scalars(select(SyllabusTopic).where(SyllabusTopic.subject_id.in_(subj_ids))).all()
            if subj_ids
            else []
        )

    t_ids = [t.id for t in topics]
    prereq_rows = (
        db.scalars(select(TopicPrerequisite).where(TopicPrerequisite.topic_id.in_(t_ids))).all()
        if t_ids
        else []
    )
    prereqs: dict[str, list[str]] = {}
    for row in prereq_rows:
        prereqs.setdefault(row.topic_id, []).append(row.prerequisite_topic_id)

    return [
        TopicOut(
            id=t.id,
            subject_id=t.subject_id,
            unit_name=t.unit_name,
            topic_name=t.topic_name,
            description=t.description,
            estimated_difficulty=t.estimated_difficulty,
            estimated_hours=t.estimated_hours,
            syllabus_relevance=t.syllabus_relevance,
            coverage_status=t.coverage_status,
            prerequisite_ids=prereqs.get(t.id, []),
        )
        for t in topics
    ]


@router.patch("/exams/{exam_id}")
def update_exam_days(
    exam_id: str,
    payload: ExamDaysUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    require_owned_subject(db, current_user.id, exam.subject_id)
    exam.exam_date = datetime.now(timezone.utc) + timedelta(days=payload.days_until)
    db.commit()
    plan = regenerate_study_plan(
        db,
        current_user.id,
        f"Updated {exam.exam_name} countdown ({payload.days_until}d left) and recomputed urgency.",
    )
    return {"exam_id": exam.id, "days_until": payload.days_until, "plan_version": plan.version}


@router.post("/syllabus/topics/{topic_id}/generate-study-aid")
def generate_topic_study_aid(
    topic_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    topic = require_owned_topic(db, current_user.id, topic_id)
    mappings = db.scalars(
        select(DocumentTopicMapping).where(DocumentTopicMapping.topic_id == topic.id)
    ).all()
    doc_ids = list({m.document_id for m in mappings})

    chunks: list[dict] = []
    if doc_ids:
        docs_by_id = {
            d.id: d for d in db.scalars(select(Document).where(Document.id.in_(doc_ids))).all()
        }
        pages = db.scalars(
            select(DocumentPage).where(DocumentPage.document_id.in_(doc_ids))
        ).all()
        for p in pages:
            if p.extracted_text.strip():
                d = docs_by_id.get(p.document_id)
                chunks.append(
                    {
                        "file_name": d.file_name if d else "Document",
                        "page_number": p.page_number,
                        "text": p.extracted_text,
                    }
                )

    aid = generate_source_grounded_study_aid(
        topic_name=topic.topic_name,
        topic_description=topic.description,
        source_chunks=chunks,
    )
    existing_texts = {n.get("text") for n in (topic.summary_notes or [])}
    merged = list(topic.summary_notes or [])
    for note in aid["notes"]:
        if note["text"] not in existing_texts:
            merged.append(note)
            existing_texts.add(note["text"])
    topic.summary_notes = merged
    db.commit()
    return {"topic_id": topic.id, "method": aid["method"], "notes": topic.summary_notes}


@router.post("/syllabus/seed-demo", status_code=status.HTTP_201_CREATED)
def seed_demo(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    delete_user_vectors(current_user.id)
    plan = seed_demo_workspace(db, current_user)
    return {"status": "seeded", "study_plan_id": plan.id, "sessions": len(plan.sessions)}


@router.post("/syllabus/reset-demo")
def reset_demo(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    delete_user_vectors(current_user.id)
    plan = seed_demo_workspace(db, current_user)
    return {"status": "reset", "study_plan_id": plan.id, "sessions": len(plan.sessions)}
