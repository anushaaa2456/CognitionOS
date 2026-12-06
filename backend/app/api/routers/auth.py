from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.engines.vector_store import delete_user_vectors
from app.models.entities import LearnerResponse, LearnerTopicState, Subject, User, UserPreferencesModel
from app.schemas.api import (
    LoginRequest,
    PreferencesUpdate,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from app.services.workspace_service import get_or_create_preferences

router = APIRouter(tags=["auth"])


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Annotated[Session, Depends(get_db)]):
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email is already registered"
        )
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()
    db.add(UserPreferencesModel(user_id=user.id))
    db.commit()
    return TokenResponse(access_token=create_access_token(user.id, user.email))


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Annotated[Session, Depends(get_db)]):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )
    return TokenResponse(access_token=create_access_token(user.id, user.email))


@router.get("/users/me", response_model=UserOut)
def get_me(current_user: Annotated[User, Depends(get_current_user)]):
    return UserOut(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        created_at=current_user.created_at,
    )


@router.patch("/users/me/preferences")
def update_preferences(
    payload: PreferencesUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    prefs = get_or_create_preferences(db, current_user.id)
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(prefs, field, val)
    db.commit()
    db.refresh(prefs)
    return {
        "daily_available_hours": prefs.daily_available_hours,
        "buffer_percent": prefs.buffer_percent,
        "preferred_block_minutes": prefs.preferred_block_minutes,
        "freeze_next_24h": prefs.freeze_next_24h,
        "weights": {
            "w_frequency": prefs.w_frequency,
            "w_marks": prefs.w_marks,
            "w_recurrence": prefs.w_recurrence,
            "w_syllabus": prefs.w_syllabus,
            "tau_days": prefs.tau_days,
            "coverage_floor": prefs.coverage_floor,
        },
    }


@router.get("/users/me/export")
def export_user_data(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """GDPR/PRD Section 13 learner data export endpoint."""
    subjects = db.scalars(select(Subject).where(Subject.user_id == current_user.id)).all()
    states = db.scalars(
        select(LearnerTopicState).where(LearnerTopicState.user_id == current_user.id)
    ).all()
    responses = db.scalars(
        select(LearnerResponse).where(LearnerResponse.user_id == current_user.id)
    ).all()
    return {
        "user": {"id": current_user.id, "email": current_user.email, "full_name": current_user.full_name},
        "subjects": [{"id": s.id, "code": s.code, "name": s.subject_name} for s in subjects],
        "topic_states": [
            {
                "topic_id": st.topic_id,
                "proficiency": st.estimated_proficiency,
                "retention": st.estimated_retention,
                "evidence_count": st.evidence_count,
            }
            for st in states
        ],
        "response_count": len(responses),
    }


@router.delete("/users/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_user_account(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    user_id = current_user.id
    db.delete(current_user)
    db.commit()
    delete_user_vectors(user_id)
