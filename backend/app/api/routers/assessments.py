from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from pydantic import BaseModel, Field

from app.core.security import get_current_user
from app.db.session import get_db
from app.engines.cognitive import update_learner_state_from_response
from app.models.entities import (
    Assessment,
    AssessmentQuestion,
    LearnerResponse,
    LearnerTopicState,
    Question,
    User,
)
from app.schemas.api import AssessmentCreate, AssessmentResponseCreate
from app.services.workspace_service import (
    regenerate_study_plan,
    require_owned_subject,
    require_owned_topic,
)

router = APIRouter(tags=["assessments"])


class QuickResponseCreate(BaseModel):
    question_id: str
    topic_id: str
    cognitive_type: str = "application"
    is_correct: bool
    confidence_rating: float = Field(default=75.0, ge=0.0, le=100.0)
    hints_used: int = Field(default=0, ge=0, le=10)
    response_time_seconds: float = Field(default=40.0, ge=0.5, le=3600.0)


@router.post("/assessments", status_code=status.HTTP_201_CREATED)
def create_assessment(
    payload: AssessmentCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    require_owned_subject(db, current_user.id, payload.subject_id)
    if payload.topic_id:
        require_owned_topic(db, current_user.id, payload.topic_id)

    assessment = Assessment(
        user_id=current_user.id,
        subject_id=payload.subject_id,
        assessment_type=payload.assessment_type,
    )
    db.add(assessment)
    db.flush()

    if payload.question_ids:
        questions = db.scalars(
            select(Question).where(
                Question.id.in_(payload.question_ids),
                Question.subject_id == payload.subject_id,
            )
        ).all()
    else:
        all_q = db.scalars(
            select(Question)
            .options(selectinload(Question.topic_mappings))
            .where(Question.subject_id == payload.subject_id)
        ).all()
        if payload.topic_id:
            questions = [
                q
                for q in all_q
                if any(m.topic_id == payload.topic_id for m in q.topic_mappings)
            ] or list(all_q)[:5]
        else:
            questions = list(all_q)[:5]

    if not questions and payload.topic_id:
        # Create a topic-grounded diagnostic prompt if no PYQ question exists yet
        q = Question(
            subject_id=payload.subject_id,
            source_type="document_generated",
            question_text="Diagnostic application check for selected syllabus topic.",
            marks=5,
            question_format="Short Answer",
            cognitive_type="application",
            difficulty=3,
        )
        db.add(q)
        db.flush()
        questions = [q]

    items_out = []
    for q in questions:
        aq = AssessmentQuestion(assessment_id=assessment.id, question_id=q.id, difficulty=q.difficulty)
        db.add(aq)
        db.flush()
        items_out.append(
            {
                "assessment_question_id": aq.id,
                "question_id": q.id,
                "question_text": q.question_text,
                "cognitive_type": q.cognitive_type,
                "marks": q.marks,
            }
        )

    db.commit()
    return {
        "assessment_id": assessment.id,
        "subject_id": assessment.subject_id,
        "assessment_type": assessment.assessment_type,
        "items": items_out,
    }


@router.post("/assessments/{assessment_id}/responses", status_code=status.HTTP_201_CREATED)
def submit_assessment_response(
    assessment_id: str,
    payload: AssessmentResponseCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    assessment = db.get(Assessment, assessment_id)
    if assessment is None or assessment.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Assessment not found")

    aq = db.get(AssessmentQuestion, payload.assessment_question_id)
    if aq is None or aq.assessment_id != assessment.id:
        raise HTTPException(status_code=404, detail="Assessment question not found")

    q = db.scalar(
        select(Question).options(selectinload(Question.topic_mappings)).where(Question.id == aq.question_id)
    )
    if q is None:
        raise HTTPException(status_code=404, detail="Underlying question not found")

    topic_id = q.topic_mappings[0].topic_id if q.topic_mappings else None
    if topic_id is None:
        raise HTTPException(status_code=400, detail="Question has no mapped syllabus topic")

    db.add(
        LearnerResponse(
            assessment_question_id=aq.id,
            user_id=current_user.id,
            topic_id=topic_id,
            cognitive_type=q.cognitive_type,
            is_correct=payload.is_correct,
            response_time_seconds=payload.response_time_seconds,
            confidence_rating=payload.confidence_rating,
            hints_used=payload.hints_used,
            attempt_number=payload.attempt_number,
        )
    )

    state = db.scalar(
        select(LearnerTopicState).where(
            LearnerTopicState.user_id == current_user.id,
            LearnerTopicState.topic_id == topic_id,
        )
    )
    if state is None:
        state = LearnerTopicState(user_id=current_user.id, topic_id=topic_id)
        db.add(state)
        db.flush()

    update_learner_state_from_response(
        state,
        cognitive_type=q.cognitive_type,
        is_correct=payload.is_correct,
        confidence_rating=payload.confidence_rating,
        hints_used=payload.hints_used,
    )
    db.commit()

    # Trigger adaptive replanning if an active plan exists or create initial plan
    plan = regenerate_study_plan(
        db,
        current_user.id,
        (
            f"Replanned after {'correct' if payload.is_correct else 'incorrect'} "
            f"{q.cognitive_type} response ({payload.confidence_rating:.0f}% confidence)."
        ),
    )

    return {
        "topic_id": topic_id,
        "updated_proficiency": state.estimated_proficiency,
        "updated_retention": state.estimated_retention,
        "confidence_calibration": state.confidence_calibration,
        "replanned_version": plan.version,
    }


@router.post("/assessments/quick-response", status_code=status.HTTP_201_CREATED)
def submit_quick_response(
    payload: QuickResponseCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    topic = require_owned_topic(db, current_user.id, payload.topic_id)
    q = db.get(Question, payload.question_id)
    if q is None or q.subject_id != topic.subject_id:
        raise HTTPException(status_code=404, detail="Question not found")

    assessment = Assessment(
        user_id=current_user.id,
        subject_id=topic.subject_id,
        assessment_type="diagnostic",
    )
    db.add(assessment)
    db.flush()
    aq = AssessmentQuestion(assessment_id=assessment.id, question_id=q.id, difficulty=q.difficulty)
    db.add(aq)
    db.flush()

    db.add(
        LearnerResponse(
            assessment_question_id=aq.id,
            user_id=current_user.id,
            topic_id=topic.id,
            cognitive_type=payload.cognitive_type,
            is_correct=payload.is_correct,
            response_time_seconds=payload.response_time_seconds,
            confidence_rating=payload.confidence_rating,
            hints_used=payload.hints_used,
            attempt_number=1,
        )
    )

    state = db.scalar(
        select(LearnerTopicState).where(
            LearnerTopicState.user_id == current_user.id,
            LearnerTopicState.topic_id == topic.id,
        )
    )
    if state is None:
        state = LearnerTopicState(user_id=current_user.id, topic_id=topic.id)
        db.add(state)
        db.flush()

    update_learner_state_from_response(
        state,
        cognitive_type=payload.cognitive_type,
        is_correct=payload.is_correct,
        confidence_rating=payload.confidence_rating,
        hints_used=payload.hints_used,
    )
    db.commit()

    plan = regenerate_study_plan(
        db,
        current_user.id,
        (
            f"Updated {topic.topic_name} after {'correct' if payload.is_correct else 'incorrect'} "
            f"{payload.cognitive_type} response ({payload.confidence_rating:.0f}% confidence)."
        ),
    )
    return {"topic_id": topic.id, "replanned_version": plan.version}


@router.get("/users/me/performance")
def get_my_performance(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    responses = db.scalars(
        select(LearnerResponse)
        .where(LearnerResponse.user_id == current_user.id)
        .order_by(LearnerResponse.created_at.desc())
    ).all()
    total = len(responses)
    correct = sum(1 for r in responses if r.is_correct)
    return {
        "total_responses": total,
        "correct_responses": correct,
        "overall_accuracy": round(correct / total, 3) if total else 0.0,
        "recent": [
            {
                "id": r.id,
                "topic_id": r.topic_id,
                "cognitive_type": r.cognitive_type,
                "is_correct": r.is_correct,
                "confidence_rating": r.confidence_rating,
                "created_at": r.created_at,
            }
            for r in responses[:20]
        ],
    }
