from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.entities import LearnerTopicState, StudyPlan, StudySession, User
from app.schemas.api import SessionCompleteRequest, StudyPlanOut
from app.services.workspace_service import regenerate_study_plan

router = APIRouter(tags=["planning"])


def _serialize_plan(plan: StudyPlan) -> StudyPlanOut:
    sessions_sorted = sorted(plan.sessions, key=lambda s: (s.day_offset, s.scheduled_start))
    return StudyPlanOut(
        id=plan.id,
        version=plan.version,
        status=plan.status,
        total_required_hours=plan.total_required_hours,
        usable_capacity_hours=plan.usable_capacity_hours,
        buffer_hours_reserved=plan.buffer_hours_reserved,
        shortfall_hours=plan.shortfall_hours,
        replan_summary=plan.replan_summary,
        sessions=[
            {
                "id": s.id,
                "topic_id": s.topic_id,
                "day_offset": s.day_offset,
                "scheduled_start": s.scheduled_start,
                "scheduled_end": s.scheduled_end,
                "activity_type": s.activity_type,
                "completion_status": s.completion_status,
                "actual_minutes_spent": s.actual_minutes_spent,
                "frozen": s.frozen,
                "linked_resource_ref": s.linked_resource_ref,
                "plan_reason": s.plan_reason,
                "priority_score_at_scheduling": s.priority_score_at_scheduling,
            }
            for s in sessions_sorted
        ],
    )


@router.post("/study-plans/generate", response_model=StudyPlanOut, status_code=status.HTTP_201_CREATED)
def generate_study_plan(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    plan = regenerate_study_plan(db, current_user.id, "Generated personalised adaptive timetable.")
    return _serialize_plan(plan)


@router.get("/study-plans/current", response_model=StudyPlanOut)
def get_current_study_plan(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    plan = db.scalar(
        select(StudyPlan)
        .options(selectinload(StudyPlan.sessions))
        .where(StudyPlan.user_id == current_user.id, StudyPlan.status == "active")
        .order_by(StudyPlan.version.desc())
    )
    if plan is None:
        plan = regenerate_study_plan(db, current_user.id, "Initial adaptive study plan.")
    return _serialize_plan(plan)


@router.post("/study-sessions/{session_id}/complete", response_model=StudyPlanOut)
def complete_study_session(
    session_id: str,
    payload: SessionCompleteRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    sess = db.get(StudySession, session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Study session not found")
    plan = db.get(StudyPlan, sess.plan_id)
    if plan is None or plan.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Study session not found")

    sess.completion_status = "completed"
    sess.actual_minutes_spent = payload.actual_minutes_spent

    state = db.scalar(
        select(LearnerTopicState).where(
            LearnerTopicState.user_id == current_user.id,
            LearnerTopicState.topic_id == sess.topic_id,
        )
    )
    if state is not None:
        state.hours_completed = round(state.hours_completed + payload.actual_minutes_spent / 60.0, 2)
        state.estimated_retention = round(min(0.97, state.estimated_retention + 0.08), 3)
        state.days_since_last_practice = 0

    db.commit()
    updated = regenerate_study_plan(
        db, current_user.id, "Completed study session; preserved progress and updated remaining hours."
    )
    return _serialize_plan(updated)


@router.post("/study-sessions/{session_id}/miss", response_model=StudyPlanOut)
def mark_session_missed(
    session_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    sess = db.get(StudySession, session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Study session not found")
    plan = db.get(StudyPlan, sess.plan_id)
    if plan is None or plan.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Study session not found")

    sess.completion_status = "missed"
    db.commit()
    updated = regenerate_study_plan(
        db, current_user.id, "Marked session as missed; reallocated deficit across upcoming capacity."
    )
    return _serialize_plan(updated)


@router.post("/study-plans/recalculate", response_model=StudyPlanOut)
def recalculate_study_plan(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    updated = regenerate_study_plan(
        db, current_user.id, "Manual recalculation triggered from updated priorities/availability."
    )
    return _serialize_plan(updated)
