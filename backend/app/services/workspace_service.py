from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from fastapi import HTTPException, status

from app.engines.scoring import ScoringConfig, TopicPriorityResult, compute_topic_priorities
from app.engines.scheduler import generate_adaptive_schedule
from app.models.entities import (
    Document,
    Exam,
    LearnerResponse,
    LearnerTopicState,
    Question,
    QuestionPaper,
    StudyPlan,
    StudySession,
    Subject,
    SyllabusTopic,
    TopicPrerequisite,
    User,
    UserPreferencesModel,
)
from app.services.demo_seed_data import (
    clear_user_academic_data,
    populate_rich_section20_workspace,
)


def get_or_create_preferences(db: Session, user_id: str) -> UserPreferencesModel:
    prefs = db.scalar(select(UserPreferencesModel).where(UserPreferencesModel.user_id == user_id))
    if prefs is None:
        prefs = UserPreferencesModel(user_id=user_id)
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
    return prefs


def require_owned_subject(db: Session, user_id: str, subject_id: str) -> Subject:
    subj = db.get(Subject, subject_id)
    if subj is None or subj.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")
    return subj


def require_owned_topic(db: Session, user_id: str, topic_id: str) -> SyllabusTopic:
    topic = db.get(SyllabusTopic, topic_id)
    if topic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    require_owned_subject(db, user_id, topic.subject_id)
    return topic


def require_owned_document(db: Session, user_id: str, document_id: str) -> Document:
    doc = db.scalar(
        select(Document)
        .options(selectinload(Document.topic_mappings), selectinload(Document.pages))
        .where(Document.id == document_id)
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    require_owned_subject(db, user_id, doc.subject_id)
    return doc


def require_owned_paper(db: Session, user_id: str, paper_id: str) -> QuestionPaper:
    paper = db.get(QuestionPaper, paper_id)
    if paper is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question paper not found")
    require_owned_subject(db, user_id, paper.subject_id)
    return paper


def load_user_academic_graph(db: Session, user_id: str) -> dict:
    subjects = db.scalars(select(Subject).where(Subject.user_id == user_id)).all()
    subject_ids = [s.id for s in subjects]
    if not subject_ids:
        return {
            "subjects": [],
            "topics": [],
            "exams": [],
            "documents": [],
            "papers": [],
            "questions": [],
            "learner_states": [],
            "prereqs_by_topic": {},
            "preferences": get_or_create_preferences(db, user_id),
        }

    topics = db.scalars(select(SyllabusTopic).where(SyllabusTopic.subject_id.in_(subject_ids))).all()
    topic_ids = [t.id for t in topics]
    exams = db.scalars(
        select(Exam).options(selectinload(Exam.topic_scopes)).where(Exam.subject_id.in_(subject_ids))
    ).all()
    documents = db.scalars(
        select(Document)
        .options(selectinload(Document.topic_mappings))
        .where(Document.subject_id.in_(subject_ids))
    ).all()
    papers = db.scalars(select(QuestionPaper).where(QuestionPaper.subject_id.in_(subject_ids))).all()
    questions = db.scalars(
        select(Question)
        .options(selectinload(Question.topic_mappings))
        .where(Question.subject_id.in_(subject_ids))
    ).all()
    learner_states = db.scalars(
        select(LearnerTopicState).where(LearnerTopicState.user_id == user_id)
    ).all()

    prereq_rows = (
        db.scalars(select(TopicPrerequisite).where(TopicPrerequisite.topic_id.in_(topic_ids))).all()
        if topic_ids
        else []
    )
    prereqs_by_topic: dict[str, list[str]] = {}
    for row in prereq_rows:
        prereqs_by_topic.setdefault(row.topic_id, []).append(row.prerequisite_topic_id)

    return {
        "subjects": subjects,
        "topics": topics,
        "exams": exams,
        "documents": documents,
        "papers": papers,
        "questions": questions,
        "learner_states": learner_states,
        "prereqs_by_topic": prereqs_by_topic,
        "preferences": get_or_create_preferences(db, user_id),
    }


def compute_user_priorities(db: Session, user_id: str) -> tuple[dict, list[TopicPriorityResult]]:
    graph = load_user_academic_graph(db, user_id)
    prefs: UserPreferencesModel = graph["preferences"]
    cfg = ScoringConfig(
        w_f=prefs.w_frequency,
        w_m=prefs.w_marks,
        w_r=prefs.w_recurrence,
        w_s=prefs.w_syllabus,
        tau_days=prefs.tau_days,
        coverage_floor=prefs.coverage_floor,
    )
    priorities = compute_topic_priorities(
        topics=graph["topics"],
        exams=graph["exams"],
        papers=graph["papers"],
        questions=graph["questions"],
        learner_states=graph["learner_states"],
        prerequisites_by_topic=graph["prereqs_by_topic"],
        config=cfg,
    )
    return graph, priorities


def regenerate_study_plan(db: Session, user_id: str, reason: str) -> StudyPlan:
    graph, priorities = compute_user_priorities(db, user_id)
    prefs: UserPreferencesModel = graph["preferences"]

    current_plan = db.scalar(
        select(StudyPlan)
        .options(selectinload(StudyPlan.sessions))
        .where(StudyPlan.user_id == user_id, StudyPlan.status == "active")
        .order_by(StudyPlan.version.desc())
    )
    prev_sessions = current_plan.sessions if current_plan else []
    next_version = (current_plan.version + 1) if current_plan else 1

    if current_plan is not None:
        current_plan.status = "superseded"

    schedule = generate_adaptive_schedule(
        topics=graph["topics"],
        priorities=priorities,
        exams=graph["exams"],
        documents=graph["documents"],
        learner_states=graph["learner_states"],
        prerequisites_by_topic=graph["prereqs_by_topic"],
        daily_available_hours=prefs.daily_available_hours,
        buffer_percent=prefs.buffer_percent,
        preferred_block_minutes=prefs.preferred_block_minutes,
        freeze_next_24h=prefs.freeze_next_24h,
        previous_sessions=prev_sessions,
    )

    new_plan = StudyPlan(
        user_id=user_id,
        version=next_version,
        status="active",
        total_required_hours=schedule.total_required_hours,
        usable_capacity_hours=schedule.usable_capacity_hours,
        buffer_hours_reserved=schedule.buffer_hours_reserved,
        shortfall_hours=schedule.shortfall_hours,
        replan_summary=reason,
    )
    db.add(new_plan)
    db.flush()

    for spec in schedule.sessions:
        db.add(
            StudySession(
                plan_id=new_plan.id,
                topic_id=spec.topic_id,
                day_offset=spec.day_offset,
                scheduled_start=spec.scheduled_start,
                scheduled_end=spec.scheduled_end,
                activity_type=spec.activity_type,
                completion_status=spec.completion_status,
                actual_minutes_spent=spec.actual_minutes_spent,
                frozen=spec.frozen,
                linked_resource_ref=spec.linked_resource_ref,
                plan_reason=spec.plan_reason,
                priority_score_at_scheduling=spec.priority_score_at_scheduling,
            )
        )

    db.commit()
    return db.scalar(
        select(StudyPlan).options(selectinload(StudyPlan.sessions)).where(StudyPlan.id == new_plan.id)
    )


def seed_demo_workspace(db: Session, user: User) -> StudyPlan:
    """Populate the full Section 20 three-exam engineering scenario."""
    clear_user_academic_data(db, user.id)
    populate_rich_section20_workspace(db, user)
    return regenerate_study_plan(db, user.id, "Seeded Section 20 demonstration workspace.")


def build_workspace_bootstrap(db: Session, user: User) -> dict:
    """Serialize all subjects, exams, topics, docs, PYQs, states, priorities, and plan for the React UI."""
    now = datetime.now(timezone.utc)
    graph, priorities = compute_user_priorities(db, user.id)
    prefs: UserPreferencesModel = graph["preferences"]

    plan = db.scalar(
        select(StudyPlan)
        .options(selectinload(StudyPlan.sessions))
        .where(StudyPlan.user_id == user.id, StudyPlan.status == "active")
        .order_by(StudyPlan.version.desc())
    )
    if plan is None and graph["topics"]:
        plan = regenerate_study_plan(db, user.id, "Initial adaptive study plan.")

    responses = db.scalars(
        select(LearnerResponse)
        .where(LearnerResponse.user_id == user.id)
        .order_by(LearnerResponse.created_at.desc())
        .limit(20)
    ).all()

    def _days_left(dt: datetime) -> int:
        aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        return max(0, int((aware - now).total_seconds() // 86400))

    sessions_sorted = sorted(plan.sessions, key=lambda s: (s.day_offset, s.scheduled_start)) if plan else []
    topic_subject_map = {t.id: t.subject_id for t in graph["topics"]}

    return {
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name},
        "preferences": {
            "studentName": user.full_name,
            "institution": "B.Tech Engineering — Semester V",
            "semesterLabel": "Autumn Semester 2026",
            "dailyAvailableHours": prefs.daily_available_hours,
            "bufferPercent": prefs.buffer_percent,
            "preferredBlockMinutes": prefs.preferred_block_minutes,
            "freezeNext24Hours": prefs.freeze_next_24h,
            "weights": {
                "wF": prefs.w_frequency,
                "wM": prefs.w_marks,
                "wR": prefs.w_recurrence,
                "wS": prefs.w_syllabus,
                "tauDays": prefs.tau_days,
                "coverageFloor": prefs.coverage_floor,
            },
        },
        "subjects": [
            {
                "id": s.id,
                "code": s.code,
                "name": s.subject_name,
                "semester": s.semester,
                "credits": s.credits,
                "color": s.color_hex,
                "description": s.description,
            }
            for s in graph["subjects"]
        ],
        "exams": [
            {
                "id": e.id,
                "subjectId": e.subject_id,
                "name": e.exam_name,
                "examType": e.exam_type,
                "daysUntil": _days_left(e.exam_date),
                "totalMarks": e.total_marks,
                "weightPercent": e.weight_percent,
                "scopedTopicIds": [sc.topic_id for sc in e.topic_scopes],
            }
            for e in graph["exams"]
        ],
        "topics": [
            {
                "id": t.id,
                "subjectId": t.subject_id,
                "unitName": t.unit_name,
                "name": t.topic_name,
                "description": t.description,
                "estimatedDifficulty": t.estimated_difficulty,
                "estimatedHours": t.estimated_hours,
                "syllabusRelevance": t.syllabus_relevance,
                "prerequisiteIds": graph["prereqs_by_topic"].get(t.id, []),
                "coverageStatus": t.coverage_status,
                "summaryNotes": t.summary_notes or [],
            }
            for t in graph["topics"]
        ],
        "documents": [
            {
                "id": d.id,
                "subjectId": d.subject_id,
                "fileName": d.file_name,
                "fileType": d.file_type,
                "pageCount": d.page_count,
                "extractionStatus": d.processing_status,
                "extractionQualityPercent": d.extraction_quality_percent,
                "uploadedAt": d.uploaded_at.date().isoformat(),
                "topicMappings": [
                    {
                        "topicId": m.topic_id,
                        "pageReference": m.page_reference,
                        "confidence": m.mapping_confidence,
                        "userVerified": m.user_verified,
                    }
                    for m in d.topic_mappings
                ],
            }
            for d in graph["documents"]
        ],
        "papers": [
            {
                "id": p.id,
                "subjectId": p.subject_id,
                "title": p.title,
                "year": p.examination_year,
                "maxPaperMarks": p.total_marks,
                "totalAvailableMarks": p.total_available_marks,
                "extractionStatus": "clean_text",
            }
            for p in graph["papers"]
        ],
        "questions": [
            {
                "id": q.id,
                "paperId": q.paper_id,
                "subjectId": q.subject_id,
                "sourceType": q.source_type,
                "questionText": q.question_text,
                "marks": q.marks,
                "questionFormat": q.question_format,
                "cognitiveType": q.cognitive_type,
                "difficulty": q.difficulty,
                "topicMappings": [
                    {
                        "topicId": m.topic_id,
                        "marksShare": m.marks_share,
                        "confidence": m.mapping_confidence,
                        "userVerified": m.user_verified,
                    }
                    for m in q.topic_mappings
                ],
                "options": q.options,
                "correctOptionIndex": q.correct_option_index,
                "hint": q.hint,
                "solutionExplanation": q.solution_explanation,
                "sourceCitation": q.source_citation,
            }
            for q in graph["questions"]
        ],
        "learnerStates": [
            {
                "topicId": st.topic_id,
                "proficiency": st.estimated_proficiency,
                "retention": st.estimated_retention,
                "confidenceCalibration": st.confidence_calibration,
                "definitionCorrect": st.definition_correct,
                "definitionTotal": st.definition_total,
                "applicationCorrect": st.application_correct,
                "applicationTotal": st.application_total,
                "evidenceSource": st.evidence_source,
                "evidenceCount": st.evidence_count,
                "daysSinceLastPractice": st.days_since_last_practice,
                "hoursCompleted": st.hours_completed,
            }
            for st in graph["learner_states"]
        ],
        "responseHistory": [
            {
                "id": r.id,
                "questionId": r.assessment_question_id,
                "topicId": r.topic_id,
                "cognitiveType": r.cognitive_type,
                "isCorrect": r.is_correct,
                "confidencePercent": int(round(r.confidence_rating)),
                "hintsUsed": r.hints_used,
                "responseTimeSeconds": int(round(r.response_time_seconds)),
                "timestamp": r.created_at.strftime("%H:%M"),
            }
            for r in responses
        ],
        "priorities": [
            {
                "topicId": pr.topic_id,
                "F": pr.f_score,
                "M": pr.m_score,
                "R": pr.r_score,
                "S": pr.s_score,
                "P": pr.pyq_priority,
                "effectiveMastery": pr.effective_mastery,
                "G": pr.knowledge_gap,
                "D": pr.days_until_exam,
                "U": pr.urgency,
                "Q": pr.overall_priority,
                "papersAppearingIn": pr.papers_appearing_in,
                "totalPapersInSubject": pr.total_papers_in_subject,
                "historicalMarksShare": pr.historical_marks_share,
                "lowConfidenceMappingCount": pr.low_confidence_mapping_count,
                "evidenceLevel": pr.evidence_level,
                "prerequisitesMet": pr.prerequisites_met,
                "blockingPrerequisiteIds": pr.blocking_prerequisite_ids,
                "recommendedActivity": pr.recommended_activity,
                "explanation": pr.explanation,
            }
            for pr in priorities
        ],
        "studyPlan": {
            "version": plan.version if plan else 1,
            "generatedAt": plan.created_at.strftime("%I:%M %p") if plan else "Now",
            "totalRequiredHours": plan.total_required_hours if plan else 0.0,
            "usableCapacityHours": plan.usable_capacity_hours if plan else 0.0,
            "bufferHoursReserved": plan.buffer_hours_reserved if plan else 0.0,
            "shortfallHours": plan.shortfall_hours if plan else 0.0,
            "droppedOrDeferredTopicIds": [],
            "replanSummary": plan.replan_summary if plan else "",
            "sessions": [
                {
                    "id": s.id,
                    "dayOffset": s.day_offset,
                    "slotLabel": f"{s.scheduled_start.strftime('%H:%M')} – {s.scheduled_end.strftime('%H:%M')}",
                    "startHour": s.scheduled_start.hour,
                    "durationMinutes": max(15, int((s.scheduled_end - s.scheduled_start).total_seconds() // 60)),
                    "topicId": s.topic_id,
                    "subjectId": topic_subject_map.get(s.topic_id, ""),
                    "activityType": s.activity_type,
                    "status": s.completion_status,
                    "frozen": s.frozen,
                    "linkedResourceRef": s.linked_resource_ref,
                    "reason": s.plan_reason,
                    "priorityScoreAtScheduling": s.priority_score_at_scheduling,
                }
                for s in sessions_sorted
            ],
        },
    }
