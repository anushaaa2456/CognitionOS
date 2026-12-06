from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Iterable


@dataclass(frozen=True)
class ScoringConfig:
    w_f: float = 0.30
    w_m: float = 0.25
    w_r: float = 0.25
    w_s: float = 0.20
    tau_days: float = 7.0
    coverage_floor: float = 0.12


@dataclass(frozen=True)
class TopicPriorityResult:
    topic_id: str
    f_score: float
    m_score: float
    r_score: float
    s_score: float
    pyq_priority: float
    effective_mastery: float
    knowledge_gap: float
    days_until_exam: int
    urgency: float
    overall_priority: float
    question_count: int
    marks_total: float
    papers_appearing_in: int
    total_papers_in_subject: int
    historical_marks_share: int
    low_confidence_mapping_count: int
    evidence_level: str
    prerequisites_met: bool
    blocking_prerequisite_ids: list[str]
    recommended_activity: str
    explanation: str


def compute_topic_priorities(
    *,
    topics: Iterable,
    exams: Iterable,
    papers: Iterable,
    questions: Iterable,
    learner_states: Iterable,
    prerequisites_by_topic: dict[str, list[str]],
    config: ScoringConfig,
    now: datetime | None = None,
) -> list[TopicPriorityResult]:
    """Compute transparent PYQ priority P_i, gap G_i, urgency U_i, and overall Q_i."""
    ref_now = now or datetime.now(timezone.utc)
    topic_list = list(topics)
    exam_list = list(exams)
    paper_list = list(papers)
    question_list = list(questions)
    state_by_topic = {s.topic_id: s for s in learner_states}
    paper_by_id = {p.id: p for p in paper_list}

    subject_paper_counts: dict[str, int] = {}
    for paper in paper_list:
        subject_paper_counts[paper.subject_id] = subject_paper_counts.get(paper.subject_id, 0) + 1

    raw_stats: dict[str, dict] = {
        t.id: {
            "question_count": 0,
            "raw_marks_sum": 0.0,
            "normalized_marks_sum": 0.0,
            "paper_ids": set(),
            "low_conf": 0,
        }
        for t in topic_list
    }

    for q in question_list:
        if q.source_type != "pyq" or not q.paper_id:
            continue
        paper = paper_by_id.get(q.paper_id)
        denom = max(1, paper.total_available_marks) if paper else 100
        for mapping in q.topic_mappings:
            st = raw_stats.get(mapping.topic_id)
            if not st:
                continue
            st["question_count"] += 1
            st["raw_marks_sum"] += float(mapping.marks_share)
            st["normalized_marks_sum"] += float(mapping.marks_share) / denom
            st["paper_ids"].add(q.paper_id)
            if mapping.mapping_confidence < 0.78 and not mapping.user_verified:
                st["low_conf"] += 1

    max_freq_by_subj: dict[str, int] = {}
    max_marks_by_subj: dict[str, float] = {}
    total_subj_marks: dict[str, float] = {}

    for t in topic_list:
        st = raw_stats[t.id]
        max_freq_by_subj[t.subject_id] = max(
            max_freq_by_subj.get(t.subject_id, 1), st["question_count"]
        )
        max_marks_by_subj[t.subject_id] = max(
            max_marks_by_subj.get(t.subject_id, 0.01), st["normalized_marks_sum"]
        )
        total_subj_marks[t.subject_id] = total_subj_marks.get(t.subject_id, 0.0) + st["raw_marks_sum"]

    results: list[TopicPriorityResult] = []
    weight_sum = (config.w_f + config.w_m + config.w_r + config.w_s) or 1.0

    for t in topic_list:
        st = raw_stats[t.id]
        total_papers = max(1, subject_paper_counts.get(t.subject_id, 1))
        max_freq = max(1, max_freq_by_subj.get(t.subject_id, 1))
        max_marks = max(0.01, max_marks_by_subj.get(t.subject_id, 0.01))

        f_i = min(1.0, st["question_count"] / max_freq)
        m_i = min(1.0, st["normalized_marks_sum"] / max_marks)
        r_i = min(1.0, len(st["paper_ids"]) / total_papers)
        s_i = max(0.0, min(1.0, float(t.syllabus_relevance)))

        p_i = (
            config.w_f * f_i + config.w_m * m_i + config.w_r * r_i + config.w_s * s_i
        ) / weight_sum

        l_state = state_by_topic.get(t.id)
        prof = float(l_state.estimated_proficiency) if l_state else 0.30
        ret = float(l_state.estimated_retention) if l_state else 0.80
        effective_mastery = max(0.0, min(1.0, prof * ret))
        g_i = 1.0 - effective_mastery

        scoped_exams = [
            e
            for e in exam_list
            if e.subject_id == t.subject_id
            and (not e.topic_scopes or any(sc.topic_id == t.id for sc in e.topic_scopes))
        ]
        min_days = 14
        exam_weight_factor = 1.0
        if scoped_exams:
            def _days_left(ex) -> int:
                dt = ex.exam_date if ex.exam_date.tzinfo else ex.exam_date.replace(tzinfo=timezone.utc)
                return max(0, int((dt - ref_now).total_seconds() // 86400))

            earliest = min(scoped_exams, key=_days_left)
            min_days = _days_left(earliest)
            exam_weight_factor = 0.75 + 0.50 * (earliest.weight_percent / 100.0)

        u_i = min(1.25, math.exp(-min_days / max(1.0, config.tau_days)) * exam_weight_factor)
        hours_done = float(l_state.hours_completed) if l_state else 0.0
        unstudied_floor = config.coverage_floor * s_i * u_i if hours_done < 0.25 else 0.0
        q_i = max(unstudied_floor, p_i * g_i * u_i)

        prereq_ids = prerequisites_by_topic.get(t.id, [])
        blocking = [
            pid
            for pid in prereq_ids
            if (state_by_topic.get(pid).estimated_proficiency if state_by_topic.get(pid) else 0.0) < 0.55
        ]

        def_acc = (
            l_state.definition_correct / l_state.definition_total
            if l_state and l_state.definition_total > 0
            else None
        )
        app_acc = (
            l_state.application_correct / l_state.application_total
            if l_state and l_state.application_total > 0
            else None
        )

        rec_act = "concept_study"
        if hours_done == 0 and t.coverage_status != "covered":
            rec_act = "concept_study"
        elif def_acc is not None and app_acc is not None and app_acc < def_acc - 0.15:
            rec_act = "application_practice"
        elif prof >= 0.72 and ret < 0.82:
            rec_act = "spaced_revision"
        elif prof >= 0.72 and min_days <= 5:
            rec_act = "mock_assessment"
        elif prof >= 0.45:
            rec_act = "application_practice"

        paper_hits = len(st["paper_ids"])
        ev_count = l_state.evidence_count if l_state else 0
        if paper_hits >= 3 and ev_count >= 6 and st["low_conf"] == 0:
            ev_level = "High"
        elif paper_hits >= 2 or ev_count >= 4:
            ev_level = "Moderate"
        else:
            ev_level = "Limited"

        reasons: list[str] = []
        if p_i >= 0.65:
            reasons.append(f"high historical exam priority ({paper_hits}/{total_papers} papers)")
        if def_acc is not None and app_acc is not None and app_acc < def_acc - 0.15:
            reasons.append(
                f"application accuracy ({round(app_acc * 100)}%) lags definitions ({round(def_acc * 100)}%)"
            )
        elif g_i >= 0.55:
            reasons.append(f"large knowledge gap ({round(g_i * 100)}%)")
        if min_days <= 7:
            reasons.append(f"exam in {min_days} day{'s' if min_days != 1 else ''}")

        explanation = (
            f"Prioritised due to {', '.join(reasons)}."
            if reasons
            else f"Scheduled to maintain syllabus coverage and retention ({round(ret * 100)}%)."
        )

        subj_total = max(1.0, total_subj_marks.get(t.subject_id, 1.0))
        hist_share = round((st["raw_marks_sum"] / subj_total) * 100)

        results.append(
            TopicPriorityResult(
                topic_id=t.id,
                f_score=round(f_i, 4),
                m_score=round(m_i, 4),
                r_score=round(r_i, 4),
                s_score=round(s_i, 4),
                pyq_priority=round(p_i, 4),
                effective_mastery=round(effective_mastery, 4),
                knowledge_gap=round(g_i, 4),
                days_until_exam=min_days,
                urgency=round(u_i, 4),
                overall_priority=round(q_i, 4),
                question_count=st["question_count"],
                marks_total=round(st["raw_marks_sum"], 2),
                papers_appearing_in=paper_hits,
                total_papers_in_subject=total_papers,
                historical_marks_share=hist_share,
                low_confidence_mapping_count=st["low_conf"],
                evidence_level=ev_level,
                prerequisites_met=len(blocking) == 0,
                blocking_prerequisite_ids=blocking,
                recommended_activity=rec_act,
                explanation=explanation,
            )
        )

    results.sort(key=lambda r: r.overall_priority, reverse=True)
    return results
