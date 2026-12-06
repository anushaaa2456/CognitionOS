import csv
import math
from pathlib import Path
import random

from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

from app.engines.bkt import BKTParams, BayesianKnowledgeTracer, fit_bkt_params


def expected_calibration_error(y_true: list[int], y_prob: list[float], n_bins: int = 10) -> float:
    """Compute binned Expected Calibration Error (ECE)."""
    if not y_true:
        return 0.0
    total = len(y_true)
    ece = 0.0
    for b in range(n_bins):
        lo = b / n_bins
        hi = (b + 1) / n_bins
        indices = [
            i for i, p in enumerate(y_prob) if (lo <= p < hi) or (b == n_bins - 1 and p == 1.0)
        ]
        if not indices:
            continue
        avg_conf = sum(y_prob[i] for i in indices) / len(indices)
        avg_acc = sum(y_true[i] for i in indices) / len(indices)
        ece += (len(indices) / total) * abs(avg_acc - avg_conf)
    return round(ece, 4)


def generate_longitudinal_cohort(
    n_learners: int = 150,
    skills_per_learner: int = 3,
    attempts_per_skill: int = 16,
    seed: int = 42,
) -> list[tuple[str, list[tuple[bool, float]]]]:
    """
    Generate a longitudinal student-skill interaction cohort with heterogeneous prior ability,
    latent learning transitions, slip/guess noise, and multi-day retention gaps.
    Returns [(learner_id, [(is_correct, days_elapsed), ...]), ...].
    """
    rng = random.Random(seed)
    records: list[tuple[str, list[tuple[bool, float]]]] = []

    for l_idx in range(n_learners):
        learner_id = f"student_{l_idx:03d}"
        # Learner-level latent heterogeneity
        ability_offset = rng.uniform(-0.12, 0.14)
        for _ in range(skills_per_learner):
            p_init = max(0.08, min(0.65, 0.24 + ability_offset + rng.uniform(-0.08, 0.08)))
            p_transit = max(0.10, min(0.36, 0.20 + ability_offset * 0.4 + rng.uniform(-0.04, 0.04)))
            p_slip = 0.11
            p_guess = 0.21
            tau_forget = 22.0

            known = rng.random() < p_init
            seq: list[tuple[bool, float]] = []
            for step in range(attempts_per_skill):
                # Delayed intervals simulate spaced practice & forgetting
                days_gap = 0.0 if step == 0 else rng.choice([1.0, 2.0, 4.0, 7.0, 12.0])
                if known and days_gap >= 7.0 and rng.random() < (1.0 - math.exp(-days_gap / tau_forget)) * 0.35:
                    known = False

                p_corr = (1.0 - p_slip) if known else p_guess
                obs = rng.random() < p_corr
                seq.append((obs, days_gap))

                if not known and rng.random() < p_transit:
                    known = True

            records.append((learner_id, seq))

    return records


def load_assistments_sequences(csv_path: Path, max_sequences: int = 1500) -> list[tuple[str, list[tuple[bool, float]]]]:
    """
    Optional loader for ASSISTments Skill-Builder CSV (user_id, skill_id, correct).
    Preserves learner-level grouping so splits never leak across train/test.
    """
    grouped: dict[tuple[str, str], list[tuple[bool, float]]] = {}
    with open(csv_path, newline="", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        for row in reader:
            uid = row.get("user_id") or row.get("student_id")
            sid = row.get("skill_id") or row.get("problem_id")
            corr = row.get("correct")
            if uid is None or sid is None or corr is None:
                continue
            try:
                is_corr = int(float(corr)) == 1
            except ValueError:
                continue
            grouped.setdefault((uid, sid), []).append((is_corr, 1.0))
            if len(grouped) >= max_sequences:
                break
    return [(uid, seq) for (uid, _), seq in grouped.items() if len(seq) >= 4]


def _predict_ewma(sequences: list[list[tuple[bool, float]]], alpha: float = 0.28, init_val: float = 0.40) -> tuple[list[int], list[float]]:
    y_true: list[int] = []
    y_prob: list[float] = []
    for seq in sequences:
        est = init_val
        for obs, _ in seq:
            y_true.append(int(obs))
            y_prob.append(max(1e-4, min(1.0 - 1e-4, est)))
            est = (1.0 - alpha) * est + alpha * (1.0 if obs else 0.0)
    return y_true, y_prob


def _predict_global_mean(sequences: list[list[tuple[bool, float]]], mean_p: float) -> tuple[list[int], list[float]]:
    y_true: list[int] = []
    y_prob: list[float] = []
    for seq in sequences:
        for obs, _ in seq:
            y_true.append(int(obs))
            y_prob.append(max(1e-4, min(1.0 - 1e-4, mean_p)))
    return y_true, y_prob


def _eval_metrics(y_true: list[int], y_prob: list[float]) -> dict[str, float]:
    return {
        "auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "log_loss": round(float(log_loss(y_true, y_prob)), 4),
        "brier": round(float(brier_score_loss(y_true, y_prob)), 4),
        "ece": expected_calibration_error(y_true, y_prob),
    }


def run_kt_benchmark(csv_path: Path | None = None) -> dict:
    """
    Run learner-level train/test split (zero leakage) comparing:
    1. Global Train Mean Baseline
    2. EWMA (alpha=0.28)
    3. Standard BKT (no forgetting decay)
    4. BKT + Exponential Forgetting Decay
    """
    if csv_path and csv_path.exists():
        dataset_name = f"ASSISTments CSV ({csv_path.name})"
        records = load_assistments_sequences(csv_path)
    else:
        dataset_name = "Longitudinal Multi-Skill Cohort (150 learners, 7,200 interactions)"
        records = generate_longitudinal_cohort()

    # Strict learner-level split (67% train learners, 33% held-out test learners)
    learners = sorted({lid for lid, _ in records})
    split_idx = max(1, int(len(learners) * 0.67))
    train_learners = set(learners[:split_idx])

    train_seqs = [seq for lid, seq in records if lid in train_learners]
    test_seqs = [seq for lid, seq in records if lid not in train_learners]

    train_obs = [int(obs) for seq in train_seqs for obs, _ in seq]
    train_mean = sum(train_obs) / max(1, len(train_obs))

    # Fit BKT parameters strictly on training learners
    fitted_no_decay = fit_bkt_params(train_seqs, forget_tau_days=0.0)
    fitted_with_decay = fit_bkt_params(train_seqs, forget_tau_days=24.0)

    # Evaluate on held-out test learners sequentially in time
    y_mean_t, y_mean_p = _predict_global_mean(test_seqs, train_mean)
    y_ewma_t, y_ewma_p = _predict_ewma(test_seqs, alpha=0.28, init_val=train_mean)

    tracer_no_decay = BayesianKnowledgeTracer(fitted_no_decay)
    y_bkt0_t: list[int] = []
    y_bkt0_p: list[float] = []
    for seq in test_seqs:
        preds, _ = tracer_no_decay.trace_sequence(seq)
        for p, (obs, _) in zip(preds, seq):
            y_bkt0_t.append(int(obs))
            y_bkt0_p.append(p)

    tracer_decay = BayesianKnowledgeTracer(fitted_with_decay)
    y_bktd_t: list[int] = []
    y_bktd_p: list[float] = []
    for seq in test_seqs:
        preds, _ = tracer_decay.trace_sequence(seq)
        for p, (obs, _) in zip(preds, seq):
            y_bktd_t.append(int(obs))
            y_bktd_p.append(p)

    return {
        "dataset": dataset_name,
        "train_learners": len(train_learners),
        "test_learners": len(learners) - len(train_learners),
        "test_interactions": len(y_bktd_t),
        "fitted_bkt_params": {
            "p_init": fitted_with_decay.p_init,
            "p_transit": fitted_with_decay.p_transit,
            "p_slip": fitted_with_decay.p_slip,
            "p_guess": fitted_with_decay.p_guess,
            "forget_tau_days": fitted_with_decay.forget_tau_days,
        },
        "models": {
            "global_mean_baseline": _eval_metrics(y_mean_t, y_mean_p),
            "ewma_alpha_0_28": _eval_metrics(y_ewma_t, y_ewma_p),
            "bkt_standard": _eval_metrics(y_bkt0_t, y_bkt0_p),
            "bkt_with_forgetting": _eval_metrics(y_bktd_t, y_bktd_p),
        },
    }
