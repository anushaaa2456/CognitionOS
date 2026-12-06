from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.engines.bkt import BayesianKnowledgeTracer
from app.engines.cognitive import apply_exponential_retention_decay, build_cognitive_summary
from app.models.entities import LearnerResponse, LearnerTopicState, Recommendation, User
from app.services.workspace_service import compute_user_priorities, require_owned_topic

router = APIRouter(tags=["cognitive"])


def _compute_bkt_by_topic(db: Session, user_id: str, states: list[LearnerTopicState]) -> dict[str, float]:
    tracer = BayesianKnowledgeTracer()
    responses = list(
        db.scalars(
            select(LearnerResponse)
            .where(LearnerResponse.user_id == user_id)
            .order_by(LearnerResponse.created_at.asc())
        ).all()
    )
    by_topic: dict[str, list[LearnerResponse]] = {}
    for r in responses:
        by_topic.setdefault(r.topic_id, []).append(r)

    bkt_scores: dict[str, float] = {}
    for st in states:
        seq = by_topic.get(st.topic_id, [])
        if not seq:
            bkt_scores[st.topic_id] = round(st.estimated_proficiency, 4)
            continue
        p_known = tracer.params.p_init
        prev_ts = seq[0].created_at
        for idx, resp in enumerate(seq):
            gap = 0.0 if idx == 0 else max(0.0, (resp.created_at - prev_ts).total_seconds() / 86400.0)
            p_known = tracer.update(p_known, resp.is_correct, days_elapsed=gap)
            prev_ts = resp.created_at
        bkt_scores[st.topic_id] = p_known
    return bkt_scores


@router.get("/cognitive-profile")
def get_cognitive_profile(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    states = list(
        db.scalars(
            select(LearnerTopicState).where(LearnerTopicState.user_id == current_user.id)
        ).all()
    )
    summary = build_cognitive_summary(states)
    bkt_map = _compute_bkt_by_topic(db, current_user.id, states)
    return {
        "summary": summary,
        "topic_states": [
            {
                "topic_id": s.topic_id,
                "proficiency": s.estimated_proficiency,
                "bkt_mastery": bkt_map.get(s.topic_id, s.estimated_proficiency),
                "retention": s.estimated_retention,
                "confidence_calibration": s.confidence_calibration,
                "definition_correct": s.definition_correct,
                "definition_total": s.definition_total,
                "application_correct": s.application_correct,
                "application_total": s.application_total,
                "evidence_source": s.evidence_source,
                "evidence_count": s.evidence_count,
            }
            for s in states
        ],
    }


@router.get("/topics/{topic_id}/knowledge-state")
def get_topic_knowledge_state(
    topic_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    topic = require_owned_topic(db, current_user.id, topic_id)
    state = db.scalar(
        select(LearnerTopicState).where(
            LearnerTopicState.user_id == current_user.id,
            LearnerTopicState.topic_id == topic.id,
        )
    )
    bkt_map = _compute_bkt_by_topic(db, current_user.id, [state] if state else [])
    return {
        "topic_id": topic.id,
        "topic_name": topic.topic_name,
        "proficiency": state.estimated_proficiency if state else 0.30,
        "bkt_mastery": bkt_map.get(topic.id, 0.30) if state else 0.30,
        "retention": state.estimated_retention if state else 0.80,
        "confidence_calibration": state.confidence_calibration if state else 0.0,
        "evidence_source": state.evidence_source if state else "self_reported",
        "evidence_count": state.evidence_count if state else 0,
    }


@router.get("/recommendations")
def get_recommendations(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    graph, priorities = compute_user_priorities(db, current_user.id)
    topic_map = {t.id: t for t in graph["topics"]}

    recs_out = []
    for pr in priorities[:5]:
        t = topic_map.get(pr.topic_id)
        if not t:
            continue
        recs_out.append(
            {
                "topic_id": pr.topic_id,
                "topic_name": t.topic_name,
                "recommended_activity": pr.recommended_activity,
                "overall_priority": pr.overall_priority,
                "pyq_priority": pr.pyq_priority,
                "knowledge_gap": pr.knowledge_gap,
                "urgency": pr.urgency,
                "evidence_level": pr.evidence_level,
                "prerequisites_met": pr.prerequisites_met,
                "explanation": pr.explanation,
            }
        )

    if recs_out:
        top = recs_out[0]
        db.add(
            Recommendation(
                user_id=current_user.id,
                topic_id=top["topic_id"],
                recommendation_type=top["recommended_activity"],
                explanation=top["explanation"],
            )
        )
        db.commit()

    return {"recommendations": recs_out}


@router.post("/cognitive-profile/simulate-decay")
def simulate_retention_decay_endpoint(
    days: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    states = list(
        db.scalars(
            select(LearnerTopicState).where(LearnerTopicState.user_id == current_user.id)
        ).all()
    )
    apply_exponential_retention_decay(states, max(1, min(30, days)))
    db.commit()
    return {"simulated_days": days, "topics_updated": len(states)}
