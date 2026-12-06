from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable

from app.engines.scoring import TopicPriorityResult


@dataclass(frozen=True)
class PlannedSessionSpec:
    topic_id: str
    day_offset: int
    scheduled_start: datetime
    scheduled_end: datetime
    activity_type: str
    completion_status: str
    actual_minutes_spent: int
    frozen: bool
    linked_resource_ref: str
    plan_reason: str
    priority_score_at_scheduling: float


@dataclass(frozen=True)
class ScheduleGenerationResult:
    sessions: list[PlannedSessionSpec]
    total_required_hours: float
    usable_capacity_hours: float
    buffer_hours_reserved: float
    shortfall_hours: float
    dropped_topic_ids: list[str]


def generate_adaptive_schedule(
    *,
    topics: Iterable,
    priorities: list[TopicPriorityResult],
    exams: Iterable,
    documents: Iterable,
    learner_states: Iterable,
    prerequisites_by_topic: dict[str, list[str]],
    daily_available_hours: float,
    buffer_percent: int,
    preferred_block_minutes: int,
    freeze_next_24h: bool,
    previous_sessions: Iterable = (),
    now: datetime | None = None,
) -> ScheduleGenerationResult:
    """Constraint-aware greedy scheduler with 24h stability freeze and shortfall reporting."""
    ref_now = (now or datetime.now(timezone.utc)).replace(minute=0, second=0, microsecond=0)
    topic_by_id = {t.id: t for t in topics}
    state_by_topic = {s.topic_id: s for s in learner_states}
    priority_by_topic = {p.topic_id: p for p in priorities}
    exam_list = list(exams)
    doc_list = list(documents)

    horizon_days = 14
    daily_total_min = round(daily_available_hours * 60)
    buffer_min_per_day = round(daily_total_min * (buffer_percent / 100.0))
    usable_min_per_day = max(60, daily_total_min - buffer_min_per_day)

    preserved: list[PlannedSessionSpec] = []
    used_min_per_day: dict[int, int] = {d: 0 for d in range(horizon_days)}
    queued_hours: dict[str, float] = {}
    first_day: dict[str, int] = {}

    for prev in previous_sessions:
        keep = prev.completion_status in ("completed", "missed") or (
            freeze_next_24h and prev.day_offset == 0 and prev.completion_status == "scheduled"
        )
        if not keep:
            continue
        dur_min = max(15, int((prev.scheduled_end - prev.scheduled_start).total_seconds() // 60))
        preserved.append(
            PlannedSessionSpec(
                topic_id=prev.topic_id,
                day_offset=prev.day_offset,
                scheduled_start=prev.scheduled_start,
                scheduled_end=prev.scheduled_end,
                activity_type=prev.activity_type,
                completion_status=prev.completion_status,
                actual_minutes_spent=prev.actual_minutes_spent,
                frozen=prev.frozen,
                linked_resource_ref=prev.linked_resource_ref,
                plan_reason=prev.plan_reason,
                priority_score_at_scheduling=prev.priority_score_at_scheduling,
            )
        )
        if prev.completion_status != "missed":
            used_min_per_day[prev.day_offset] = used_min_per_day.get(prev.day_offset, 0) + dur_min
            if prev.topic_id not in first_day or prev.day_offset < first_day[prev.topic_id]:
                first_day[prev.topic_id] = prev.day_offset
        if prev.completion_status == "scheduled":
            queued_hours[prev.topic_id] = queued_hours.get(prev.topic_id, 0.0) + dur_min / 60.0

    remaining_hours: dict[str, float] = {}
    exam_day_by_topic: dict[str, int] = {}
    total_required_hours = 0.0

    for p in priorities:
        t = topic_by_id.get(p.topic_id)
        if not t:
            continue
        ls = state_by_topic.get(t.id)
        done_h = float(ls.hours_completed) if ls else 0.0
        prof = float(ls.estimated_proficiency) if ls else 0.25

        def_acc = ls.definition_correct / ls.definition_total if ls and ls.definition_total > 0 else None
        app_acc = ls.application_correct / ls.application_total if ls and ls.application_total > 0 else None
        remedial = 1.0 if (def_acc is not None and app_acc is not None and app_acc < def_acc - 0.15) else 0.0

        target_h = max(0.5, float(t.estimated_hours) * (1.0 - prof * 0.45) + remedial)
        total_required_hours += max(0.0, target_h - done_h)
        rem = max(0.0, round(target_h - done_h - queued_hours.get(t.id, 0.0), 2))
        if rem > 0.2:
            remaining_hours[t.id] = rem
            exam_day_by_topic[t.id] = max(1, p.days_until_exam) if exam_list else 13

    def _resource_ref(topic_id: str) -> str:
        for doc in doc_list:
            for m in doc.topic_mappings:
                if m.topic_id == topic_id:
                    return f"{doc.file_name} ({m.page_reference})"
        return "No uploaded PDF — use syllabus guide / AI baseline"

    generated: list[PlannedSessionSpec] = list(preserved)
    allocated_hours_by_topic: dict[str, float] = dict(queued_hours)

    for day in range(horizon_days):
        avail = usable_min_per_day - used_min_per_day.get(day, 0)
        slot_hour = 17 + (used_min_per_day.get(day, 0) // 60)

        while avail >= min(45, preferred_block_minutes):
            alloc = min(preferred_block_minutes, avail)
            eligible: list[tuple[float, str]] = []
            for tid, rem in remaining_hours.items():
                if rem <= 0.15 or day >= exam_day_by_topic.get(tid, 14):
                    continue
                prereqs = prerequisites_by_topic.get(tid, [])
                ready = all(
                    (state_by_topic.get(pid).estimated_proficiency if state_by_topic.get(pid) else 0.0) >= 0.50
                    or (pid in first_day and first_day[pid] <= day)
                    for pid in prereqs
                )
                if not ready:
                    continue
                boost = 1.25 if exam_day_by_topic.get(tid, 14) - day <= 2 else 1.0
                # Diminishing marginal return prevents one topic from starving remaining syllabus coverage
                marginal = 1.0 / (1.0 + 0.65 * allocated_hours_by_topic.get(tid, 0.0))
                eligible.append((priority_by_topic[tid].overall_priority * boost * marginal, tid))

            if eligible:
                eligible.sort(reverse=True)
                chosen_tid = eligible[0][1]
            else:
                fallback = [
                    tid
                    for tid, rem in remaining_hours.items()
                    if rem > 0.15 and day < exam_day_by_topic.get(tid, 14)
                ]
                if not fallback:
                    break
                chosen_tid = max(
                    fallback,
                    key=lambda tid: priority_by_topic[tid].overall_priority
                    / (1.0 + 0.65 * allocated_hours_by_topic.get(tid, 0.0)),
                )

            rem = remaining_hours[chosen_tid]
            remaining_hours[chosen_tid] = max(0.0, rem - alloc / 60.0)
            allocated_hours_by_topic[chosen_tid] = allocated_hours_by_topic.get(chosen_tid, 0.0) + alloc / 60.0
            if chosen_tid not in first_day:
                first_day[chosen_tid] = day

            pr = priority_by_topic[chosen_tid]
            act_type = pr.recommended_activity
            if exam_day_by_topic.get(chosen_tid, 14) - day <= 1:
                act_type = "mock_assessment"
            elif rem <= 1.0 and pr.effective_mastery > 0.50:
                act_type = "spaced_revision"

            day_base = ref_now + timedelta(days=day)
            start_dt = day_base.replace(hour=min(22, slot_hour))
            end_dt = start_dt + timedelta(minutes=alloc)

            generated.append(
                PlannedSessionSpec(
                    topic_id=chosen_tid,
                    day_offset=day,
                    scheduled_start=start_dt,
                    scheduled_end=end_dt,
                    activity_type=act_type,
                    completion_status="scheduled",
                    actual_minutes_spent=0,
                    frozen=freeze_next_24h and day == 0,
                    linked_resource_ref=_resource_ref(chosen_tid),
                    plan_reason=pr.explanation,
                    priority_score_at_scheduling=pr.overall_priority,
                )
            )
            avail -= alloc
            slot_hour += max(1, alloc // 60)

    dropped = [tid for tid, rem in remaining_hours.items() if rem > 0.25]
    shortfall = round(sum(remaining_hours[tid] for tid in dropped), 1)
    generated.sort(key=lambda s: (s.day_offset, s.scheduled_start))

    return ScheduleGenerationResult(
        sessions=generated,
        total_required_hours=round(total_required_hours, 1),
        usable_capacity_hours=round((usable_min_per_day * horizon_days) / 60.0, 1),
        buffer_hours_reserved=round((buffer_min_per_day * horizon_days) / 60.0, 1),
        shortfall_hours=shortfall,
        dropped_topic_ids=dropped,
    )
