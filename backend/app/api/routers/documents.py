import os
from pathlib import Path
from typing import Annotated
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user
from app.db.session import SessionLocal, get_db
from app.engines.document_pipeline import (
    IMAGE_EXTENSIONS,
    extract_document_pages,
    map_pages_to_topics,
)
from app.engines.llm_extractor import generate_source_grounded_study_aid
from app.engines.vector_store import sync_subject_knowledge_base
from app.models.entities import (
    Document,
    DocumentPage,
    DocumentTopicMapping,
    Subject,
    SyllabusTopic,
    User,
)
from app.schemas.api import ConfirmDocumentMappingsRequest, DocumentOut
from app.services.workspace_service import (
    require_owned_document,
    require_owned_subject,
    require_owned_topic,
)

router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_EXTENSIONS = {".pdf", ".pptx", ".txt", ".md"} | IMAGE_EXTENSIONS


def _process_document_background(document_id: str, file_path: Path, file_type: str, subject_id: str):
    """Asynchronous document extraction + TF-IDF syllabus mapping worker."""
    with SessionLocal() as db:
        doc = db.get(Document, document_id)
        if doc is None:
            return
        extracted = extract_document_pages(file_path, file_type)
        doc.processing_status = extracted.processing_status
        doc.extraction_quality_percent = extracted.extraction_quality_percent
        doc.page_count = len(extracted.pages)

        for page in extracted.pages:
            db.add(
                DocumentPage(
                    document_id=doc.id,
                    page_number=page.page_number,
                    extracted_text=page.text,
                    extraction_method=page.method,
                )
            )

        topics = list(
            db.scalars(select(SyllabusTopic).where(SyllabusTopic.subject_id == subject_id)).all()
        )
        mapped = map_pages_to_topics(extracted.pages, topics)
        for tid, page_ref, conf in mapped:
            db.add(
                DocumentTopicMapping(
                    document_id=doc.id,
                    topic_id=tid,
                    page_reference=page_ref,
                    mapping_confidence=conf,
                    user_verified=conf >= 0.85,
                )
            )
            topic = db.get(SyllabusTopic, tid)
            if topic:
                if topic.coverage_status == "missing" and conf >= 0.75:
                    topic.coverage_status = "covered"
                elif topic.coverage_status == "missing":
                    topic.coverage_status = "partial"
                # Auto-populate source-grounded notes when topic has no uploaded notes yet
                has_uploaded = any(
                    n.get("provenance") == "uploaded_source" for n in (topic.summary_notes or [])
                )
                if not has_uploaded:
                    chunks = [
                        {
                            "file_name": doc.file_name,
                            "page_number": p.page_number,
                            "text": p.text,
                        }
                        for p in extracted.pages
                        if p.text.strip()
                    ]
                    if chunks:
                        aid = generate_source_grounded_study_aid(
                            topic_name=topic.topic_name,
                            topic_description=topic.description,
                            source_chunks=chunks,
                        )
                        topic.summary_notes = aid["notes"]

        db.commit()
        subject = db.get(Subject, subject_id)
        if subject is not None:
            try:
                sync_subject_knowledge_base(db, user_id=subject.user_id, subject_id=subject_id)
            except Exception:
                pass


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    subject_id: str = Form(...),
    file: UploadFile = File(...),
):
    require_owned_subject(db, current_user.id, subject_id)
    original_name = Path(file.filename or "upload.txt").name
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    raw_bytes = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.max_upload_mb} MB limit",
        )

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4()}_{original_name}"
    dest_path = settings.upload_dir / safe_name
    dest_path.write_bytes(raw_bytes)

    file_type = (
        "PDF"
        if ext == ".pdf"
        else "PPTX"
        if ext == ".pptx"
        else "Scanned Notes"
        if ext in IMAGE_EXTENSIONS
        else "Notes"
    )
    doc = Document(
        subject_id=subject_id,
        file_name=original_name,
        file_type=file_type,
        storage_path=str(dest_path),
        processing_status="processing",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    if os.environ.get("VERCEL"):
        # Complete extraction within request lifecycle on serverless runtimes
        _process_document_background(doc.id, dest_path, file_type, subject_id)
        db.refresh(doc)
    else:
        # Process asynchronously in background while exposing status endpoint
        background_tasks.add_task(_process_document_background, doc.id, dest_path, file_type, subject_id)

    return DocumentOut(
        id=doc.id,
        subject_id=doc.subject_id,
        file_name=doc.file_name,
        file_type=doc.file_type,
        processing_status=doc.processing_status,
        extraction_quality_percent=doc.extraction_quality_percent,
        page_count=doc.page_count,
        uploaded_at=doc.uploaded_at,
    )


@router.get("/{document_id}/status", response_model=DocumentOut)
def get_document_status(
    document_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    doc = require_owned_document(db, current_user.id, document_id)
    return DocumentOut(
        id=doc.id,
        subject_id=doc.subject_id,
        file_name=doc.file_name,
        file_type=doc.file_type,
        processing_status=doc.processing_status,
        extraction_quality_percent=doc.extraction_quality_percent,
        page_count=doc.page_count,
        uploaded_at=doc.uploaded_at,
    )


@router.get("/{document_id}/topics")
def get_document_topics(
    document_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    doc = require_owned_document(db, current_user.id, document_id)
    return {
        "document_id": doc.id,
        "processing_status": doc.processing_status,
        "page_count": doc.page_count,
        "mappings": [
            {
                "topic_id": m.topic_id,
                "page_reference": m.page_reference,
                "mapping_confidence": m.mapping_confidence,
                "user_verified": m.user_verified,
            }
            for m in doc.topic_mappings
        ],
    }


@router.post("/{document_id}/confirm-mappings")
def confirm_document_mappings(
    document_id: str,
    payload: ConfirmDocumentMappingsRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    doc = require_owned_document(db, current_user.id, document_id)
    updated = 0
    for item in payload.confirmations:
        for mapping in doc.topic_mappings:
            if mapping.topic_id == item.topic_id:
                if item.reassigned_topic_id:
                    require_owned_topic(db, current_user.id, item.reassigned_topic_id)
                    mapping.topic_id = item.reassigned_topic_id
                mapping.mapping_confidence = 0.96
                mapping.user_verified = True
                topic = db.get(SyllabusTopic, mapping.topic_id)
                if topic and topic.coverage_status == "missing":
                    topic.coverage_status = "covered"
                updated += 1
    db.commit()
    return {"document_id": doc.id, "confirmed_count": updated}


@router.get("/{document_id}/pages")
def get_document_pages(
    document_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    doc = require_owned_document(db, current_user.id, document_id)
    pages_sorted = sorted(doc.pages, key=lambda p: p.page_number)
    return {
        "document_id": doc.id,
        "file_name": doc.file_name,
        "processing_status": doc.processing_status,
        "extraction_quality_percent": doc.extraction_quality_percent,
        "pages": [
            {
                "page_number": p.page_number,
                "extraction_method": p.extraction_method,
                "extracted_text": p.extracted_text,
            }
            for p in pages_sorted
        ],
    }
