from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.engines.rag_pipeline import get_configured_llm_status, run_course_rag_copilot
from app.engines.vector_store import (
    count_subject_vectors,
    count_user_vectors,
    sync_subject_knowledge_base,
)
from app.models.entities import LearnerTopicState, User
from app.schemas.api import (
    RagAskRequest,
    RagAskResponse,
    RagReindexRequest,
    RagStatusResponse,
)
from app.services.workspace_service import require_owned_subject, require_owned_topic

router = APIRouter(prefix="/rag", tags=["rag"])


@router.get("/status", response_model=RagStatusResponse)
def get_rag_status(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    subject_id: str | None = None,
):
    """Report Chroma vector count and configured free-tier LLM/Tavily readiness."""
    llm_status = get_configured_llm_status()
    if subject_id:
        require_owned_subject(db, current_user.id, subject_id)
        sync_subject_knowledge_base(db, user_id=current_user.id, subject_id=subject_id)
        chunk_count = count_subject_vectors(current_user.id, subject_id)
    else:
        chunk_count = count_user_vectors(current_user.id)

    return RagStatusResponse(
        chroma_ready=True,
        indexed_chunk_count=chunk_count,
        llm_provider=llm_status["llm_provider"],
        llm_model=llm_status["llm_model"],
        llm_configured=llm_status["llm_configured"],
        tavily_configured=llm_status["tavily_configured"],
    )


@router.post("/reindex")
def reindex_subject_notes(
    payload: RagReindexRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Force-sync all uploaded document pages and topic notes for a subject into Chroma."""
    require_owned_subject(db, current_user.id, payload.subject_id)
    stats = sync_subject_knowledge_base(
        db,
        user_id=current_user.id,
        subject_id=payload.subject_id,
    )
    return {
        "subject_id": payload.subject_id,
        "indexed_chunks": stats["indexed_chunks"],
        "subject_chunk_count": stats["subject_chunk_count"],
    }


@router.post("/ask", response_model=RagAskResponse)
def ask_study_copilot(
    payload: RagAskRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """
    Execute the LangGraph Agentic RAG pipeline over the user's Chroma course notes,
    with BKT mastery-aware tutoring and optional Tavily web search fallback.
    """
    subject = require_owned_subject(db, current_user.id, payload.subject_id)
    topic_name: str | None = None
    mastery_probability: float | None = None

    if payload.topic_id:
        topic = require_owned_topic(db, current_user.id, payload.topic_id)
        topic_name = topic.topic_name
        state = db.scalar(
            select(LearnerTopicState).where(
                LearnerTopicState.user_id == current_user.id,
                LearnerTopicState.topic_id == topic.id,
            )
        )
        if state is not None:
            mastery_probability = state.bkt_p_know

    result = run_course_rag_copilot(
        db,
        user_id=current_user.id,
        subject_id=subject.id,
        subject_name=subject.subject_name,
        question=payload.question,
        topic_name=topic_name,
        mastery_probability=mastery_probability,
        allow_web_fallback=payload.allow_web_fallback,
        chat_history=[t.model_dump() for t in payload.chat_history],
    )
    return RagAskResponse(**result)
