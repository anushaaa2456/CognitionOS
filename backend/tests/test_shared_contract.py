from datetime import datetime, timedelta
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.engines.scheduler import generate_adaptive_schedule
from app.engines.scoring import ScoringConfig, compute_topic_priorities


FIXTURE_PATH = Path(__file__).resolve().parents[2] / "shared" / "contract_fixtures.json"


def test_python_engines_match_shared_contract_fixture():
    data = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    ref_now = datetime.fromisoformat(data["referenceNowIso"].replace("Z", "+00:00"))
    w = data["weights"]
    cfg = ScoringConfig(
        w_f=w["wF"],
        w_m=w["wM"],
        w_r=w["wR"],
        w_s=w["wS"],
        tau_days=w["tauDays"],
        coverage_floor=w["coverageFloor"],
    )

    topics = [
        SimpleNamespace(
            id=t["id"],
            subject_id=t["subjectId"],
            syllabus_relevance=t["syllabusRelevance"],
            estimated_hours=t["estimatedHours"],
            coverage_status=t["coverageStatus"],
        )
        for t in data["topics"]
    ]
    prereqs = {t["id"]: t["prerequisiteIds"] for t in data["topics"]}
    exams = [
        SimpleNamespace(
            id=e["id"],
            subject_id=e["subjectId"],
            exam_date=ref_now + timedelta(days=e["daysUntil"]),
            weight_percent=e["weightPercent"],
            topic_scopes=[SimpleNamespace(topic_id=tid) for tid in e["scopedTopicIds"]],
        )
        for e in data["exams"]
    ]
    papers = [
        SimpleNamespace(
            id=p["id"],
            subject_id=p["subjectId"],
            total_available_marks=p["totalAvailableMarks"],
        )
        for p in data["papers"]
    ]
    questions = [
        SimpleNamespace(
            id=q["id"],
            paper_id=q["paperId"],
            subject_id=q["subjectId"],
            source_type=q["sourceType"],
            topic_mappings=[
                SimpleNamespace(
                    topic_id=m["topicId"],
                    marks_share=m["marksShare"],
                    mapping_confidence=m["confidence"],
                    user_verified=m["userVerified"],
                )
                for m in q["topicMappings"]
            ],
        )
        for q in data["questions"]
    ]
    states = [
        SimpleNamespace(
            topic_id=s["topicId"],
            estimated_proficiency=s["proficiency"],
            estimated_retention=s["retention"],
            hours_completed=s["hoursCompleted"],
            definition_correct=s["definitionCorrect"],
            definition_total=s["definitionTotal"],
            application_correct=s["applicationCorrect"],
            application_total=s["applicationTotal"],
            evidence_count=s["evidenceCount"],
        )
        for s in data["learnerStates"]
    ]

    priorities = compute_topic_priorities(
        topics=topics,
        exams=exams,
        papers=papers,
        questions=questions,
        learner_states=states,
        prerequisites_by_topic=prereqs,
        config=cfg,
        now=ref_now,
    )
    assert priorities[0].topic_id == data["expected"]["topTopicId"]

    by_id = {p.topic_id: p for p in priorities}
    for tid, exp in data["expected"]["topicBreakdowns"].items():
        got = by_id[tid]
        assert got.pyq_priority == pytest.approx(exp["P"], abs=1e-3)
        assert got.knowledge_gap == pytest.approx(exp["G"], abs=1e-3)
        assert got.urgency == pytest.approx(exp["U"], abs=1e-3)
        assert got.overall_priority == pytest.approx(exp["Q"], abs=1e-3)
        assert got.recommended_activity == exp["recommendedActivity"]

    prefs = data["preferences"]
    plan = generate_adaptive_schedule(
        topics=topics,
        priorities=priorities,
        exams=exams,
        documents=[],
        learner_states=states,
        prerequisites_by_topic=prereqs,
        daily_available_hours=prefs["dailyAvailableHours"],
        buffer_percent=prefs["bufferPercent"],
        preferred_block_minutes=prefs["preferredBlockMinutes"],
        freeze_next_24h=prefs["freezeNext24Hours"],
        now=ref_now,
    )
    exp_sched = data["expected"]["schedule"]
    assert plan.total_required_hours == pytest.approx(exp_sched["totalRequiredHours"], abs=0.2)
    assert plan.usable_capacity_hours == pytest.approx(exp_sched["usableCapacityHours"], abs=0.2)
    assert plan.shortfall_hours == pytest.approx(exp_sched["shortfallHours"], abs=0.1)
    assert plan.sessions[0].topic_id == exp_sched["firstDayTopicId"]
