from pathlib import Path
from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.engines.document_pipeline import (
    ExtractedPage,
    extract_document_pages,
    map_text_to_topics,
    segment_pyq_questions,
)
from app.models.entities import (
    Document,
    DocumentPage,
    PyqTopicAnalytics,
    Question,
    QuestionPaper,
    QuestionTopicMapping,
    SyllabusTopic,
    User,
)
from app.schemas.api import ConfirmQuestionMappingRequest, PyqTopicStatOut
from app.services.workspace_service import (
    compute_user_priorities,
    require_owned_paper,
    require_owned_subject,
    require_owned_topic,
)

router = APIRouter(tags=["pyq"])


class QuestionUpdateRequest(BaseModel):
    question_text: str | None = Field(default=None, min_length=3)
    marks: int | None = Field(default=None, ge=1, le=100)
    cognitive_type: str | None = None
    question_format: str | None = None


@router.post("/pyq/upload", status_code=status.HTTP_201_CREATED)
async def upload_pyq(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    subject_id: str = Form(...),
    examination_year: int = Form(...),
    total_marks: int = Form(100),
    total_available_marks: int = Form(120),
    file: UploadFile = File(...),
):
    require_owned_subject(db, current_user.id, subject_id)
    original_name = Path(file.filename or "pyq.txt").name
    raw_bytes = await file.read()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    dest_path = settings.upload_dir / f"{uuid.uuid4()}_{original_name}"
    dest_path.write_bytes(raw_bytes)

    extracted = extract_document_pages(dest_path, "PDF")
    doc = Document(
        subject_id=subject_id,
        file_name=original_name,
        file_type="PYQ",
        storage_path=str(dest_path),
        processing_status=extracted.processing_status,
        extraction_quality_percent=extracted.extraction_quality_percent,
        page_count=len(extracted.pages),
    )
    db.add(doc)
    db.flush()

    for page in extracted.pages:
        db.add(
            DocumentPage(
                document_id=doc.id,
                page_number=page.page_number,
                extracted_text=page.text,
                extraction_method=page.method,
            )
        )

    paper = QuestionPaper(
        subject_id=subject_id,
        document_id=doc.id,
        title=original_name.rsplit(".", 1)[0],
        examination_year=examination_year,
        total_marks=total_marks,
        total_available_marks=total_available_marks,
    )
    db.add(paper)
    db.commit()
    db.refresh(paper)
    return {
        "paper_id": paper.id,
        "subject_id": paper.subject_id,
        "title": paper.title,
        "examination_year": paper.examination_year,
    }


@router.post("/pyq/{paper_id}/analyse")
def analyse_pyq(
    paper_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    paper = require_owned_paper(db, current_user.id, paper_id)
    if not paper.document_id:
        raise HTTPException(status_code=400, detail="Paper has no linked source file to analyse")
    doc = db.get(Document, paper.document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Source document not found")

    stored_pages = sorted(doc.pages, key=lambda p: p.page_number)
    if stored_pages:
        pages = [
            ExtractedPage(page_number=p.page_number, text=p.extracted_text, method=p.extraction_method)
            for p in stored_pages
        ]
    elif Path(doc.storage_path).exists():
        pages = extract_document_pages(Path(doc.storage_path), "PDF").pages
    else:
        raise HTTPException(
            status_code=404,
            detail="Extracted pages unavailable in ephemeral storage; re-upload the PYQ file.",
        )
    full_text = "\n".join(p.text for p in pages)
    segments = segment_pyq_questions(full_text)
    topics = list(
        db.scalars(select(SyllabusTopic).where(SyllabusTopic.subject_id == paper.subject_id)).all()
    )

    created_questions = 0
    for seg in segments:
        q = Question(
            paper_id=paper.id,
            subject_id=paper.subject_id,
            source_type="pyq",
            question_text=seg.question_text,
            marks=seg.marks,
            question_format=seg.question_format,
            cognitive_type=seg.cognitive_type,
        )
        db.add(q)
        db.flush()
        matches = map_text_to_topics(seg.question_text, topics)
        if not matches and topics:
            matches = [(topics[0].id, 0.52)]
        for idx, (tid, conf) in enumerate(matches[:2]):
            share = float(seg.marks) if len(matches) == 1 else round(seg.marks / min(2, len(matches)), 1)
            db.add(
                QuestionTopicMapping(
                    question_id=q.id,
                    topic_id=tid,
                    marks_share=share if idx == 0 else seg.marks - share,
                    mapping_confidence=conf,
                    user_verified=conf >= 0.85,
                )
            )
        created_questions += 1

    db.commit()
    return {"paper_id": paper.id, "extracted_questions": created_questions}


@router.get("/subjects/{subject_id}/pyq-analytics")
def get_subject_pyq_analytics(
    subject_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    require_owned_subject(db, current_user.id, subject_id)
    graph, priorities = compute_user_priorities(db, current_user.id)
    subject_topics = {t.id: t for t in graph["topics"] if t.subject_id == subject_id}
    subject_papers = [p for p in graph["papers"] if p.subject_id == subject_id]

    stats_out: list[PyqTopicStatOut] = []
    for pr in priorities:
        t = subject_topics.get(pr.topic_id)
        if t is None:
            continue

        # Persist/refresh snapshot row in pyq_topic_analytics
        row = db.scalar(select(PyqTopicAnalytics).where(PyqTopicAnalytics.topic_id == t.id))
        if row is None:
            row = PyqTopicAnalytics(topic_id=t.id)
            db.add(row)
        row.question_count = pr.question_count
        row.marks_total = pr.marks_total
        row.papers_appeared_in = pr.papers_appearing_in
        row.calculated_priority = pr.pyq_priority
        row.evidence_confidence = pr.evidence_level

        stats_out.append(
            PyqTopicStatOut(
                topic_id=t.id,
                topic_name=t.topic_name,
                question_count=pr.question_count,
                marks_total=pr.marks_total,
                papers_appeared_in=pr.papers_appearing_in,
                total_papers=len(subject_papers),
                historical_marks_share=pr.historical_marks_share,
                pyq_priority=pr.pyq_priority,
                overall_priority=pr.overall_priority,
                evidence_confidence=pr.evidence_level,
                low_confidence_mappings=pr.low_confidence_mapping_count,
            )
        )

    db.commit()
    return {
        "subject_id": subject_id,
        "papers_analysed": len(subject_papers),
        "disclaimer": (
            "Historical question frequency reflects past examinations analysed and does not "
            "guarantee future exam topics."
        ),
        "topics": stats_out,
    }


@router.post("/pyq/questions/{question_id}/confirm-mappings")
def confirm_question_mapping(
    question_id: str,
    payload: ConfirmQuestionMappingRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    q = db.scalar(
        select(Question).options(selectinload(Question.topic_mappings)).where(Question.id == question_id)
    )
    if q is None:
        raise HTTPException(status_code=404, detail="Question not found")
    require_owned_subject(db, current_user.id, q.subject_id)

    for m in q.topic_mappings:
        if m.topic_id == payload.old_topic_id:
            if payload.new_topic_id:
                require_owned_topic(db, current_user.id, payload.new_topic_id)
                m.topic_id = payload.new_topic_id
            m.mapping_confidence = 0.96
            m.user_verified = True
    db.commit()
    return {"question_id": q.id, "verified": True}


@router.patch("/pyq/questions/{question_id}")
def update_pyq_question(
    question_id: str,
    payload: QuestionUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Allow student review & correction of extracted PYQ text, marks, or format (PRD Section 9.2)."""
    q = db.scalar(
        select(Question).options(selectinload(Question.topic_mappings)).where(Question.id == question_id)
    )
    if q is None:
        raise HTTPException(status_code=404, detail="Question not found")
    require_owned_subject(db, current_user.id, q.subject_id)

    if payload.question_text is not None:
        q.question_text = payload.question_text.strip()
    if payload.cognitive_type is not None:
        q.cognitive_type = payload.cognitive_type
    if payload.question_format is not None:
        q.question_format = payload.question_format
    if payload.marks is not None:
        old_total = max(1.0, float(q.marks))
        q.marks = payload.marks
        if len(q.topic_mappings) == 1:
            q.topic_mappings[0].marks_share = float(payload.marks)
        elif len(q.topic_mappings) > 1:
            ratio = float(payload.marks) / old_total
            for m in q.topic_mappings:
                m.marks_share = round(m.marks_share * ratio, 1)

    db.commit()
    return {"question_id": q.id, "marks": q.marks, "question_text": q.question_text}
