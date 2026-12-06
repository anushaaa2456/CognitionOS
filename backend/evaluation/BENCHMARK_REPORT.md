# CognitionOS Quantitative Evaluation Report

Reproducible benchmark comparing CognitionOS algorithms against baselines using strict learner-level train/test splits and measured metrics.

## 1. Knowledge Tracing & Retention Prediction
- **Dataset:** Longitudinal Multi-Skill Cohort (150 learners, 7,200 interactions)
- **Split:** 100 train learners / 50 held-out test learners (2400 sequential predictions, zero leakage)
- **Fitted BKT Params (on train only):** `p_init=0.45`, `p_transit=0.18`, `p_slip=0.08`, `p_guess=0.2`, `tau=24.0d`

| Model | AUC ↑ | Log Loss ↓ | Brier Score ↓ | ECE ↓ |
|---|---:|---:|---:|---:|
| Global Mean Baseline | 0.5000 | 0.6723 | 0.2394 | 0.0579 |
| EWMA (alpha=0.28) | 0.6950 | 0.6578 | 0.2193 | 0.0754 |
| Standard BKT | 0.7209 | 0.5930 | 0.2025 | 0.0279 |
| **BKT + Forgetting Decay** | **0.7147** | **0.5975** | **0.2050** | **0.0276** |

## 2. PYQ Question-to-Topic Mapping
- **Evaluation Set:** 36 labelled engineering exam questions across 12 syllabus topics (including paraphrased prompts and OCR spacing noise).

| Mapper | Top-1 Accuracy ↑ | Top-2 Recall ↑ | Macro-F1 ↑ |
|---|---:|---:|---:|
| Keyword Overlap Baseline | 0.9722 | 0.9722 | 0.9833 |
| **CognitionOS Dual TF-IDF (`word` + `char_wb`)** | **1.0000** | **1.0000** | **1.0000** |

## 3. Adaptive Timetable Simulation (Constrained Capacity)
- **Cohort:** 30 simulated time-constrained exam runs (~11h usable capacity vs. 15h total topic demand).

| Strategy | Simulated Exam Score (%) ↑ | Top-2 High-Yield Mastery (%) ↑ | Shortfall Detection |
|---|---:|---:|---:|
| Fixed Equal-Time Round-Robin | 76.72% | 75.83% | Not tracked |
| **CognitionOS Adaptive Scheduler** | **79.61%** (+2.90 pts) | **88.10%** | 100.0% |
