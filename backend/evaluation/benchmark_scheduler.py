from datetime import datetime, timedelta, timezone
import random
from types import SimpleNamespace

from app.engines.scheduler import generate_adaptive_schedule
from app.engines.scoring import ScoringConfig, compute_topic_priorities


def run_scheduler_benchmark(n_simulations: int = 30, seed: int = 7) -> dict:
    """
    Simulate 30 constrained-time exam preparation runs (6 days until End-Sem,
    3.0h/day usable study capacity, heterogeneous initial proficiency & PYQ marks weights).
    Compare Fixed Equal-Time Round-Robin Baseline vs. CognitionOS Adaptive Priority Scheduler.
    """
    rng = random.Random(seed)
    now = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)

    # 5 topics with realistic unequal historical exam marks shares (sum = 100%)
    marks_shares = {
        "t1": 0.36,  # High-yield core topic
        "t2": 0.26,  # High-yield
        "t3": 0.18,  # Medium
        "t4": 0.12,  # Lower
        "t5": 0.08,  # Lowest
    }
    est_hours = {"t1": 4.0, "t2": 3.5, "t3": 3.0, "t4": 2.5, "t5": 2.0}
    prereqs = {"t2": ["t1"], "t3": ["t1"], "t4": ["t2"], "t5": ["t3"]}

    fixed_scores: list[float] = []
    adaptive_scores: list[float] = []
    high_yield_fixed: list[float] = []
    high_yield_adaptive: list[float] = []
    shortfall_detected_count = 0

    for _ in range(n_simulations):
        init_prof = {tid: rng.uniform(0.20, 0.65) for tid in marks_shares}
        # Simulate total usable capacity of ~11h over 5 days before exam (less than ~15h total demand!)
        daily_hours = 2.6
        buffer_pct = 15

        topics = [
            SimpleNamespace(
                id=tid,
                subject_id="s1",
                syllabus_relevance=0.70 + marks_shares[tid] * 0.8,
                estimated_hours=est_hours[tid],
                coverage_status="covered",
            )
            for tid in marks_shares
        ]
        exams = [
            SimpleNamespace(
                id="ex1",
                subject_id="s1",
                exam_date=now + timedelta(days=5),
                weight_percent=50,
                topic_scopes=[],
            )
        ]
        papers = [SimpleNamespace(id=f"p{i}", subject_id="s1", total_available_marks=100) for i in range(5)]
        questions = []
        for idx, (tid, share) in enumerate(marks_shares.items()):
            for p_idx in range(max(1, round(share * 12))):
                questions.append(
                    SimpleNamespace(
                        id=f"q-{tid}-{p_idx}",
                        paper_id=f"p{p_idx % 5}",
                        subject_id="s1",
                        source_type="pyq",
                        topic_mappings=[
                            SimpleNamespace(
                                topic_id=tid,
                                marks_share=round(share * 30),
                                mapping_confidence=0.92,
                                user_verified=True,
                            )
                        ],
                    )
                )

        states = [
            SimpleNamespace(
                topic_id=tid,
                estimated_proficiency=init_prof[tid],
                estimated_retention=0.75,
                hours_completed=0.0,
                definition_correct=4,
                definition_total=5,
                application_correct=1 if tid in ("t1", "t2") else 3,
                application_total=5,
                evidence_count=6,
            )
            for tid in marks_shares
        ]

        # 1. CognitionOS Priority-Weighted Adaptive Scheduler
        priorities = compute_topic_priorities(
            topics=topics,
            exams=exams,
            papers=papers,
            questions=questions,
            learner_states=states,
            prerequisites_by_topic=prereqs,
            config=ScoringConfig(),
            now=now,
        )
        plan = generate_adaptive_schedule(
            topics=topics,
            priorities=priorities,
            exams=exams,
            documents=[],
            learner_states=states,
            prerequisites_by_topic=prereqs,
            daily_available_hours=daily_hours,
            buffer_percent=buffer_pct,
            preferred_block_minutes=60,
            freeze_next_24h=False,
            now=now,
        )
        if plan.shortfall_hours > 0:
            shortfall_detected_count += 1

        adaptive_hours = {tid: 0.0 for tid in marks_shares}
        for s in plan.sessions:
            dur = (s.scheduled_end - s.scheduled_start).total_seconds() / 3600.0
            adaptive_hours[s.topic_id] += dur

        # 2. Fixed Equal-Time Round-Robin Baseline with identical total slot budget
        fixed_hours = {tid: 0.0 for tid in marks_shares}
        tids = list(marks_shares.keys())
        for slot in range(len(plan.sessions)):
            tid = tids[slot % len(tids)]
            fixed_hours[tid] += 1.0

        # Simulate realistic diminishing-returns mastery gain after allocated study hours
        def _expected_exam_score(hours_alloc: dict[str, float]) -> tuple[float, float]:
            weighted_sum = 0.0
            for tid, w in marks_shares.items():
                gain = (1.0 - init_prof[tid]) * (1.0 - pow(0.62, hours_alloc[tid]))
                final_prof = min(0.98, init_prof[tid] + gain)
                weighted_sum += w * final_prof
            hy_mastery = (
                min(0.98, init_prof["t1"] + (1.0 - init_prof["t1"]) * (1.0 - pow(0.62, hours_alloc["t1"])))
                + min(0.98, init_prof["t2"] + (1.0 - init_prof["t2"]) * (1.0 - pow(0.62, hours_alloc["t2"])))
            ) / 2.0
            return weighted_sum * 100.0, hy_mastery * 100.0

        f_score, f_hy = _expected_exam_score(fixed_hours)
        a_score, a_hy = _expected_exam_score(adaptive_hours)
        fixed_scores.append(f_score)
        adaptive_scores.append(a_score)
        high_yield_fixed.append(f_hy)
        high_yield_adaptive.append(a_hy)

    avg_f = sum(fixed_scores) / len(fixed_scores)
    avg_a = sum(adaptive_scores) / len(adaptive_scores)
    return {
        "simulations": n_simulations,
        "fixed_round_robin_baseline": {
            "expected_exam_score_pct": round(avg_f, 2),
            "top2_high_yield_mastery_pct": round(sum(high_yield_fixed) / len(high_yield_fixed), 2),
        },
        "cognitionos_adaptive_scheduler": {
            "expected_exam_score_pct": round(avg_a, 2),
            "top2_high_yield_mastery_pct": round(sum(high_yield_adaptive) / len(high_yield_adaptive), 2),
            "expected_score_gain_pts": round(avg_a - avg_f, 2),
            "shortfall_detection_rate_pct": round((shortfall_detected_count / n_simulations) * 100, 1),
        },
    }
