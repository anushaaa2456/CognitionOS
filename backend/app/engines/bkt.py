from dataclasses import dataclass
import math
from typing import Iterable


@dataclass(frozen=True)
class BKTParams:
    p_init: float = 0.25
    p_transit: float = 0.18
    p_slip: float = 0.12
    p_guess: float = 0.20
    forget_tau_days: float = 24.0


class BayesianKnowledgeTracer:
    """
    Standard 4-parameter Bayesian Knowledge Tracing (BKT) with optional
    exponential forgetting between delayed practice intervals.
    """

    def __init__(self, params: BKTParams | None = None):
        self.params = params or BKTParams()

    def apply_elapsed_decay(self, p_known: float, days_elapsed: float) -> float:
        if days_elapsed < 3.0 or self.params.forget_tau_days <= 0:
            return p_known
        decay = math.exp(-days_elapsed / self.params.forget_tau_days)
        baseline = self.params.p_init * 0.85
        return max(0.02, min(0.99, baseline + (p_known - baseline) * decay))

    def predict_correct(self, p_known: float) -> float:
        p = self.params
        prob = p_known * (1.0 - p.p_slip) + (1.0 - p_known) * p.p_guess
        return max(1e-4, min(1.0 - 1e-4, prob))

    def update(self, p_known: float, is_correct: bool, days_elapsed: float = 0.0) -> float:
        prior = self.apply_elapsed_decay(p_known, days_elapsed)
        p = self.params
        if is_correct:
            num = prior * (1.0 - p.p_slip)
            den = num + (1.0 - prior) * p.p_guess
        else:
            num = prior * p.p_slip
            den = num + (1.0 - prior) * (1.0 - p.p_guess)
        posterior = num / max(1e-9, den)
        next_known = posterior + (1.0 - posterior) * p.p_transit
        return round(max(0.01, min(0.995, next_known)), 4)

    def trace_sequence(
        self, interactions: Iterable[tuple[bool, float]]
    ) -> tuple[list[float], float]:
        """
        Sequentially predict p(correct) before each interaction (no leakage),
        then update mastery state. Returns (predicted_probs, final_p_known).
        """
        p_known = self.params.p_init
        preds: list[float] = []
        for is_correct, days_elapsed in interactions:
            decayed_prior = self.apply_elapsed_decay(p_known, days_elapsed)
            preds.append(self.predict_correct(decayed_prior))
            p_known = self.update(p_known, is_correct, days_elapsed=days_elapsed)
        return preds, p_known


def fit_bkt_params(
    train_sequences: list[list[tuple[bool, float]]],
    forget_tau_days: float = 24.0,
) -> BKTParams:
    """
    Fit BKT parameters on training learners' sequences by minimizing sequential log-loss.
    Enforces p_slip + p_guess < 0.85 for parameter identifiability.
    """
    best_loss = float("inf")
    best_params = BKTParams(forget_tau_days=forget_tau_days)

    for p_init in (0.15, 0.25, 0.35, 0.45):
        for p_transit in (0.10, 0.18, 0.26, 0.34):
            for p_slip in (0.08, 0.14, 0.20):
                for p_guess in (0.12, 0.20, 0.28):
                    if p_slip + p_guess >= 0.85:
                        continue
                    candidate = BKTParams(
                        p_init=p_init,
                        p_transit=p_transit,
                        p_slip=p_slip,
                        p_guess=p_guess,
                        forget_tau_days=forget_tau_days,
                    )
                    tracer = BayesianKnowledgeTracer(candidate)
                    total_ll = 0.0
                    n = 0
                    for seq in train_sequences:
                        preds, _ = tracer.trace_sequence(seq)
                        for pred, (y, _) in zip(preds, seq):
                            total_ll -= math.log(pred) if y else math.log(1.0 - pred)
                            n += 1
                    avg_ll = total_ll / max(1, n)
                    if avg_ll < best_loss:
                        best_loss = avg_ll
                        best_params = candidate

    return best_params
