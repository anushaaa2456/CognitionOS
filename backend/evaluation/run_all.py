import argparse
import json
from pathlib import Path

from evaluation.benchmark_kt import run_kt_benchmark
from evaluation.benchmark_pyq import run_pyq_benchmark
from evaluation.benchmark_scheduler import run_scheduler_benchmark


def render_markdown_report(results: dict) -> str:
    kt = results["knowledge_tracing"]
    pyq = results["pyq_mapping"]
    sched = results["adaptive_scheduler"]
    m = kt["models"]

    lines = [
        "# CognitionOS Quantitative Evaluation Report",
        "",
        "Reproducible benchmark comparing CognitionOS algorithms against baselines using strict learner-level train/test splits and measured metrics.",
        "",
        "## 1. Knowledge Tracing & Retention Prediction",
        f"- **Dataset:** {kt['dataset']}",
        f"- **Split:** {kt['train_learners']} train learners / {kt['test_learners']} held-out test learners ({kt['test_interactions']} sequential predictions, zero leakage)",
        f"- **Fitted BKT Params (on train only):** `p_init={kt['fitted_bkt_params']['p_init']}`, `p_transit={kt['fitted_bkt_params']['p_transit']}`, `p_slip={kt['fitted_bkt_params']['p_slip']}`, `p_guess={kt['fitted_bkt_params']['p_guess']}`, `tau={kt['fitted_bkt_params']['forget_tau_days']}d`",
        "",
        "| Model | AUC ↑ | Log Loss ↓ | Brier Score ↓ | ECE ↓ |",
        "|---|---:|---:|---:|---:|",
        f"| Global Mean Baseline | {m['global_mean_baseline']['auc']:.4f} | {m['global_mean_baseline']['log_loss']:.4f} | {m['global_mean_baseline']['brier']:.4f} | {m['global_mean_baseline']['ece']:.4f} |",
        f"| EWMA (alpha=0.28) | {m['ewma_alpha_0_28']['auc']:.4f} | {m['ewma_alpha_0_28']['log_loss']:.4f} | {m['ewma_alpha_0_28']['brier']:.4f} | {m['ewma_alpha_0_28']['ece']:.4f} |",
        f"| Standard BKT | {m['bkt_standard']['auc']:.4f} | {m['bkt_standard']['log_loss']:.4f} | {m['bkt_standard']['brier']:.4f} | {m['bkt_standard']['ece']:.4f} |",
        f"| **BKT + Forgetting Decay** | **{m['bkt_with_forgetting']['auc']:.4f}** | **{m['bkt_with_forgetting']['log_loss']:.4f}** | **{m['bkt_with_forgetting']['brier']:.4f}** | **{m['bkt_with_forgetting']['ece']:.4f}** |",
        "",
        "## 2. PYQ Question-to-Topic Mapping",
        f"- **Evaluation Set:** {pyq['questions_evaluated']} labelled engineering exam questions across {pyq['topic_count']} syllabus topics (including paraphrased prompts and OCR spacing noise).",
        "",
        "| Mapper | Top-1 Accuracy ↑ | Top-2 Recall ↑ | Macro-F1 ↑ |",
        "|---|---:|---:|---:|",
        f"| Keyword Overlap Baseline | {pyq['keyword_overlap_baseline']['top1_accuracy']:.4f} | {pyq['keyword_overlap_baseline']['top2_recall']:.4f} | {pyq['keyword_overlap_baseline']['macro_f1']:.4f} |",
        f"| **CognitionOS Dual TF-IDF (`word` + `char_wb`)** | **{pyq['cognitionos_dual_tfidf']['top1_accuracy']:.4f}** | **{pyq['cognitionos_dual_tfidf']['top2_recall']:.4f}** | **{pyq['cognitionos_dual_tfidf']['macro_f1']:.4f}** |",
        "",
        "## 3. Adaptive Timetable Simulation (Constrained Capacity)",
        f"- **Cohort:** {sched['simulations']} simulated time-constrained exam runs (~11h usable capacity vs. 15h total topic demand).",
        "",
        "| Strategy | Simulated Exam Score (%) ↑ | Top-2 High-Yield Mastery (%) ↑ | Shortfall Detection |",
        "|---|---:|---:|---:|",
        f"| Fixed Equal-Time Round-Robin | {sched['fixed_round_robin_baseline']['expected_exam_score_pct']:.2f}% | {sched['fixed_round_robin_baseline']['top2_high_yield_mastery_pct']:.2f}% | Not tracked |",
        f"| **CognitionOS Adaptive Scheduler** | **{sched['cognitionos_adaptive_scheduler']['expected_exam_score_pct']:.2f}%** ({sched['cognitionos_adaptive_scheduler']['expected_score_gain_pts']:+.2f} pts) | **{sched['cognitionos_adaptive_scheduler']['top2_high_yield_mastery_pct']:.2f}%** | {sched['cognitionos_adaptive_scheduler']['shortfall_detection_rate_pct']}% |",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run CognitionOS evaluation benchmarks.")
    parser.add_argument("--assistments-csv", type=Path, default=None, help="Optional path to ASSISTments CSV")
    args = parser.parse_args()

    results = {
        "knowledge_tracing": run_kt_benchmark(csv_path=args.assistments_csv),
        "pyq_mapping": run_pyq_benchmark(),
        "adaptive_scheduler": run_scheduler_benchmark(),
    }

    eval_dir = Path(__file__).resolve().parent
    (eval_dir / "benchmark_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    report_md = render_markdown_report(results)
    (eval_dir / "BENCHMARK_REPORT.md").write_text(report_md, encoding="utf-8")
    print(report_md)


if __name__ == "__main__":
    main()
