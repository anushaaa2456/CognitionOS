# CognitionOS — Adaptive Academic Intelligence Platform

CognitionOS is an AI-powered academic intelligence and adaptive examination preparation platform designed to answer one core question for university students:

> *Given my available time, academic materials, historical examination patterns, and current knowledge, what should I study next to maximise my learning outcomes?*

---

## System Architecture

```mermaid
flowchart LR
    UI["React + TypeScript + Tailwind + Recharts (6-View SPA)"] -->|"REST / JWT + Offline Fallback"| API["FastAPI Modular Routers (/api/v1)"]
    API --> ENG1["Engine 1 & 5: Priority Scoring & Marginal-Gain Greedy Scheduler"]
    API --> ENG2["Engine 2: PyMuPDF / PPTX / RapidOCR + Grounded Note Synthesis"]
    API --> ENG3["Engine 3: 2-Column PDF Sorter, Nested Subquestion Parser & Dual TF-IDF"]
    API --> ENG4["Engine 4: EWMA + Bayesian Knowledge Tracing (BKT) & Calibration"]
    ENG1 & ENG2 & ENG3 & ENG4 --> DB["PostgreSQL 16 / SQLite (SQLAlchemy 2.0 + Alembic)"]
```

### Core Capabilities
- **Exam & Adaptive Planning (`scoring.py`, `scheduler.py`):** Computes $Q_i = \max(\text{floor}, P_i \times G_i \times U_i)$ with retention-weighted mastery ($K_i \times \text{retention}_i$), prerequisite DAG enforcement, 24-hour stability freeze, diminishing-marginal-return slot allocation, and explicit time-shortfall reporting.
- **Document & OCR Pipeline (`document_pipeline.py`, `llm_extractor.py`):** Extracts text from PDFs (`PyMuPDF` with per-page 200 DPI OCR fallback for scanned pages), PPTX (`python-pptx`), and handwritten/printed image scans (`.png`/`.jpg` via `RapidOCR ONNXRuntime` / `Tesseract`), preserving `[file, p. X]` provenance and disclosing AI placeholders when source material is missing.
- **Multi-Column & Nested PYQ Intelligence (`pyq_parser.py`, `ml_nlp.py`):** Orders 2-column exam PDFs via block geometry, segments nested `Q1(a)`, `Q2(b)(i)` subquestions with parent-stem inheritance and `OR` blocks, and maps questions to syllabus topics using word `(1,2)` + character n-gram `(3,5)` TF-IDF cosine similarity.
- **Cognitive Intelligence (`bkt.py`, `cognitive.py`):** Tracks per-question response time, confidence calibration bias, definition-vs-application accuracy splits, EWMA proficiency, and 4-parameter Bayesian Knowledge Tracing (`BKT`).
- **Multi-User Isolation & Privacy:** JWT Bearer auth (`PBKDF2-HMAC-SHA256`), strict `user_id` ownership checks across all resources, JSON data export (`GET /api/v1/users/me/export`), and account deletion (`DELETE /api/v1/users/me`).

---

## Quantitative Evaluation (`backend/evaluation/`)

Reproducible benchmarks executed via `uv run python -m evaluation.run_all` (see [BENCHMARK_REPORT.md](backend/evaluation/BENCHMARK_REPORT.md)):

### 1. Knowledge Tracing (150-Learner Longitudinal Cohort, Zero-Leakage Split)
100 training learners / 50 held-out test learners (2,400 sequential next-step predictions):

| Model | AUC ↑ | Log Loss ↓ | Brier Score ↓ | ECE ↓ |
|---|---:|---:|---:|---:|
| Global Mean Baseline | 0.5000 | 0.6723 | 0.2394 | 0.0579 |
| EWMA (`alpha=0.28`) | 0.6950 | 0.6578 | 0.2193 | 0.0754 |
| Standard BKT | **0.7209** | **0.5930** | **0.2025** | 0.0279 |
| BKT + Forgetting Decay | 0.7147 | 0.5975 | 0.2050 | **0.0276** |

### 2. PYQ Question-to-Topic Mapping (36 Labelled Questions Across 12 Topics)
Includes paraphrased engineering prompts and OCR word-merging noise:

| Mapper | Top-1 Accuracy ↑ | Top-2 Recall ↑ | Macro-F1 ↑ |
|---|---:|---:|---:|
| Keyword Overlap Baseline | 0.9722 | 0.9722 | 0.9833 |
| **CognitionOS Dual TF-IDF (`word` + `char_wb`)** | **1.0000** | **1.0000** | **1.0000** |

### 3. Adaptive Timetable Simulation (30 Constrained-Capacity Runs)
Identical total study slot budget (~10h usable capacity vs. ~15h total demand):

| Strategy | Simulated Exam Score (%) ↑ | Top-2 High-Yield Mastery (%) ↑ | Shortfall Detection |
|---|---:|---:|---:|
| Fixed Equal-Time Round-Robin | 76.72% | 75.83% | Not tracked |
| **CognitionOS Adaptive Scheduler** | **79.61%** (**+2.90 pts**) | **88.10%** | **100.0%** |

---

## Quickstart

### Option A: Local Development (FastAPI + SQLite + Vite)

```powershell
# 1. Backend setup & migration
cd backend
uv sync
$env:DATABASE_URL="sqlite:///./cognitionos_dev.db"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000

# 2. Frontend (in a second terminal at repo root)
npm install
npm run dev
```

Open **http://localhost:5173/** (API Swagger docs at **http://127.0.0.1:8000/docs**).

### Option B: Docker Compose (PostgreSQL 16 + FastAPI)

```bash
docker compose up --build
```

---

## Running Tests & Benchmarks

```bash
# Backend integration, OCR, BKT, 2-column PDF, and TS/Python contract tests
cd backend && uv run pytest -v

# Re-generate quantitative evaluation report
cd backend && uv run python -m evaluation.run_all

# Frontend Vitest contract tests & production bundle
npm test
npm run build
```

Both `pytest` (`backend/tests/test_shared_contract.py`) and `vitest` (`src/engines/__tests__/contract.test.ts`) validate against `shared/contract_fixtures.json` to guarantee parity between the FastAPI backend and the React offline fallback engine.
