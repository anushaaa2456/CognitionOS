import math


def update_learner_state_from_response(
    state,
    *,
    cognitive_type: str,
    is_correct: bool,
    confidence_rating: float,
    hints_used: int,
) -> None:
    """Mutate a LearnerTopicState SQLAlchemy row with transparent EWMA & calibration updates."""
    conf = max(0.0, min(1.0, confidence_rating / 100.0))
    effective_outcome = max(0.55, 1.0 - hints_used * 0.15) if is_correct else 0.0

    alpha = 0.55 if state.evidence_count == 0 else 0.28
    state.estimated_proficiency = round(
        max(0.05, min(0.99, (1.0 - alpha) * state.estimated_proficiency + alpha * effective_outcome)),
        3,
    )

    if is_correct:
        state.estimated_retention = round(min(0.98, state.estimated_retention + 0.12), 3)
    else:
        state.estimated_retention = round(max(0.35, state.estimated_retention * 0.92), 3)

    sample_bias = conf - (1.0 if is_correct else 0.0)
    state.confidence_calibration = round(0.70 * state.confidence_calibration + 0.30 * sample_bias, 3)

    if cognitive_type in ("definition", "conceptual"):
        state.definition_total += 1
        if is_correct:
            state.definition_correct += 1
    else:
        state.application_total += 1
        if is_correct:
            state.application_correct += 1

    state.evidence_source = "assessed"
    state.evidence_count += 1
    state.days_since_last_practice = 0


def apply_exponential_retention_decay(states: list, extra_days: int) -> None:
    """Simulate forgetting across topics using proficiency-adjusted decay stability."""
    for state in states:
        state.days_since_last_practice += extra_days
        stability = 10.0 + state.estimated_proficiency * 14.0
        state.estimated_retention = round(
            max(0.25, state.estimated_retention * math.exp(-extra_days / stability)),
            3,
        )


def build_cognitive_summary(states: list) -> dict:
    def_correct = sum(s.definition_correct for s in states)
    def_total = sum(s.definition_total for s in states)
    app_correct = sum(s.application_correct for s in states)
    app_total = sum(s.application_total for s in states)
    assessed = [s for s in states if s.evidence_count > 0]
    mean_bias = round(
        sum(s.confidence_calibration for s in assessed) / len(assessed), 3
    ) if assessed else 0.0

    if mean_bias > 0.09:
        cal_label = "Overconfident"
    elif mean_bias < -0.09:
        cal_label = "Underconfident"
    else:
        cal_label = "Well-Calibrated"

    def_pct = round((def_correct / def_total) * 100) if def_total > 0 else 0
    app_pct = round((app_correct / app_total) * 100) if app_total > 0 else 0

    insight = (
        f"You answered {def_correct} out of {def_total} definition/conceptual questions correctly ({def_pct}%), "
        f"vs. {app_correct} out of {app_total} application/numerical questions ({app_pct}%)."
    )
    if def_total > 0 and app_total > 0 and (def_pct - app_pct) >= 15:
        insight += " Application performance needs additional worked practice."

    return {
        "definition_correct": def_correct,
        "definition_total": def_total,
        "application_correct": app_correct,
        "application_total": app_total,
        "mean_calibration_bias": mean_bias,
        "calibration_label": cal_label,
        "headline_insight": insight,
    }
