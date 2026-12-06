from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.engines.document_pipeline import segment_pyq_questions
from app.engines.scoring import ScoringConfig, compute_topic_priorities
from app.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_cognitionos.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}", connect_args={"check_same_thread": False}
    )
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr("app.api.routers.documents.SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    test_engine.dispose()


def _register_and_headers(client: TestClient, email: str, password: str = "Secret123!") -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": email.split("@")[0]},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_auth_lifecycle(client: TestClient):
    assert client.get("/health").json()["status"] == "ok"

    headers = _register_and_headers(client, "aarav@uni.edu")
    me = client.get("/api/v1/users/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "aarav@uni.edu"

    # Duplicate email rejected
    dup = client.post(
        "/api/v1/auth/register",
        json={"email": "aarav@uni.edu", "password": "Secret123!", "full_name": "A"},
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "aarav@uni.edu", "password": "wrong"},
    )
    assert bad_login.status_code == 401


def test_cross_user_isolation(client: TestClient):
    """Verify PRD Section 17 zero cross-user data-access failure requirement."""
    headers_a = _register_and_headers(client, "usera@uni.edu")
    headers_b = _register_and_headers(client, "userb@uni.edu")

    subj_resp = client.post(
        "/api/v1/subjects",
        headers=headers_a,
        json={"code": "EC-302", "subject_name": "Signals & Systems"},
    )
    assert subj_resp.status_code == 201
    subj_id = subj_resp.json()["id"]

    # User B cannot see User A's subjects, topics, or PYQ analytics
    assert client.get("/api/v1/subjects", headers=headers_b).json() == []
    assert client.get(f"/api/v1/subjects/{subj_id}/pyq-analytics", headers=headers_b).status_code == 404
    assert (
        client.get(f"/api/v1/syllabus/topics?subject_id={subj_id}", headers=headers_b).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/exams",
            headers=headers_b,
            json={
                "subject_id": subj_id,
                "exam_name": "Hijack Exam",
                "exam_date": (datetime.now(timezone.utc) + timedelta(days=5)).isoformat(),
            },
        ).status_code
        == 404
    )


def test_document_upload_pyq_analysis_and_mapping_confirmation(client: TestClient):
    headers = _register_and_headers(client, "docs@uni.edu")
    subj_id = client.post(
        "/api/v1/subjects",
        headers=headers,
        json={"code": "CS-304", "subject_name": "Database Management Systems"},
    ).json()["id"]

    topic_id = client.post(
        "/api/v1/syllabus/topics",
        headers=headers,
        json={
            "subject_id": subj_id,
            "topic_name": "Functional Dependencies & BCNF",
            "description": "BCNF decomposition, canonical cover, lossless join",
            "estimated_hours": 3.0,
        },
    ).json()["id"]

    # Upload text notes and verify background extraction + topic mapping
    upload_resp = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        data={"subject_id": subj_id},
        files={
            "file": (
                "bcnf_notes.txt",
                b"BCNF decomposition guarantees lossless join and canonical cover checks.",
                "text/plain",
            )
        },
    )
    assert upload_resp.status_code == 202
    doc_id = upload_resp.json()["id"]

    status_resp = client.get(f"/api/v1/documents/{doc_id}/status", headers=headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["processing_status"] == "clean_text"

    topics_resp = client.get(f"/api/v1/documents/{doc_id}/topics", headers=headers).json()
    assert len(topics_resp["mappings"]) >= 1
    mapped_tid = topics_resp["mappings"][0]["topic_id"]

    confirm_resp = client.post(
        f"/api/v1/documents/{doc_id}/confirm-mappings",
        headers=headers,
        json={"confirmations": [{"topic_id": mapped_tid}]},
    )
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["confirmed_count"] == 1

    # Upload PYQ, segment questions, and compute analytics
    pyq_bytes = (
        b"Q1. Define BCNF and lossless join decomposition. [5 marks]\n"
        b"Q2. Decompose R(A,B,C,D) into BCNF using canonical cover. [12 marks]"
    )
    pyq_resp = client.post(
        "/api/v1/pyq/upload",
        headers=headers,
        data={"subject_id": subj_id, "examination_year": 2025, "total_marks": 50},
        files={"file": ("dbms_2025.txt", pyq_bytes, "text/plain")},
    )
    assert pyq_resp.status_code == 201
    paper_id = pyq_resp.json()["paper_id"]

    analyse_resp = client.post(f"/api/v1/pyq/{paper_id}/analyse", headers=headers)
    assert analyse_resp.status_code == 200
    assert analyse_resp.json()["extracted_questions"] == 2

    analytics = client.get(f"/api/v1/subjects/{subj_id}/pyq-analytics", headers=headers).json()
    assert analytics["papers_analysed"] == 1
    assert analytics["topics"][0]["topic_id"] == topic_id
    assert analytics["topics"][0]["question_count"] == 2


def test_section20_end_to_end_adaptive_loop_and_shortfall(client: TestClient):
    headers = _register_and_headers(client, "section20@uni.edu")

    # Seed Section 20 workspace
    seed = client.post("/api/v1/syllabus/seed-demo", headers=headers)
    assert seed.status_code == 201
    assert seed.json()["sessions"] > 0

    recs = client.get("/api/v1/recommendations", headers=headers).json()["recommendations"]
    assert recs[0]["topic_name"] == "Laplace & Transfer Functions"

    subj_id = client.get("/api/v1/subjects", headers=headers).json()[0]["id"]
    laplace_id = recs[0]["topic_id"]

    # Create assessment & submit an overconfident incorrect application response
    assess = client.post(
        "/api/v1/assessments",
        headers=headers,
        json={
            "subject_id": subj_id,
            "assessment_type": "application_drill",
            "topic_id": laplace_id,
        },
    ).json()
    aq_id = assess["items"][0]["assessment_question_id"]

    submit = client.post(
        f"/api/v1/assessments/{assess['assessment_id']}/responses",
        headers=headers,
        json={
            "assessment_question_id": aq_id,
            "is_correct": False,
            "response_time_seconds": 85.0,
            "confidence_rating": 90.0,
            "hints_used": 1,
        },
    ).json()
    assert submit["updated_proficiency"] < 0.38
    assert submit["replanned_version"] >= 2

    profile = client.get("/api/v1/cognitive-profile", headers=headers).json()
    assert profile["summary"]["application_total"] >= 11

    # Complete and miss sessions -> triggers replanning
    plan_v2 = client.get("/api/v1/study-plans/current", headers=headers).json()
    first_sess_id = plan_v2["sessions"][0]["id"]
    plan_v3 = client.post(
        f"/api/v1/study-sessions/{first_sess_id}/complete",
        headers=headers,
        json={"actual_minutes_spent": 60},
    ).json()
    assert plan_v3["version"] > plan_v2["version"]

    # Reduce daily capacity to 1h -> verify explicit shortfall reporting
    client.patch(
        "/api/v1/users/me/preferences",
        headers=headers,
        json={"daily_available_hours": 1.0, "buffer_percent": 20, "freeze_next_24h": False},
    )
    tight_plan = client.post("/api/v1/study-plans/recalculate", headers=headers).json()
    assert tight_plan["shortfall_hours"] > 0

    # Export data works cleanly
    exported = client.get("/api/v1/users/me/export", headers=headers).json()
    assert exported["response_count"] >= 2

    # Bootstrap endpoint returns complete React state payload
    boot = client.get("/api/v1/workspace/bootstrap", headers=headers)
    assert boot.status_code == 200
    boot_json = boot.json()
    assert len(boot_json["subjects"]) == 3
    assert len(boot_json["topics"]) == 13
    assert len(boot_json["priorities"]) == 13
    assert boot_json["studyPlan"]["version"] >= 1

    # Update exam countdown & quick-response flow
    exam_id = boot_json["exams"][0]["id"]
    upd_ex = client.patch(f"/api/v1/exams/{exam_id}", headers=headers, json={"days_until": 3})
    assert upd_ex.status_code == 200

    playable_q = next(q for q in boot_json["questions"] if q.get("options"))
    qr = client.post(
        "/api/v1/assessments/quick-response",
        headers=headers,
        json={
            "question_id": playable_q["id"],
            "topic_id": playable_q["topicMappings"][0]["topicId"],
            "cognitive_type": playable_q["cognitiveType"],
            "is_correct": True,
            "confidence_rating": 80.0,
            "hints_used": 0,
        },
    )
    assert qr.status_code == 201

    reset = client.post("/api/v1/syllabus/reset-demo", headers=headers)
    assert reset.status_code == 200
    assert reset.json()["status"] == "reset"
    reset_profile = client.get("/api/v1/cognitive-profile", headers=headers).json()
    assert reset_profile["summary"]["definition_total"] == 51


def test_scoring_prevents_zero_collapse_and_segments_pyq():
    class DummyTopic:
        def __init__(self, id, subject_id, syllabus_relevance, coverage_status="covered"):
            self.id = id
            self.subject_id = subject_id
            self.syllabus_relevance = syllabus_relevance
            self.coverage_status = coverage_status

    class DummyState:
        def __init__(self, topic_id, prof, ret):
            self.topic_id = topic_id
            self.estimated_proficiency = prof
            self.estimated_retention = ret
            self.hours_completed = 1.0
            self.definition_correct = 2
            self.definition_total = 2
            self.application_correct = 2
            self.application_total = 2
            self.evidence_count = 4

    # Even at 100% proficiency, retention < 1 keeps knowledge gap G_i > 0
    results = compute_topic_priorities(
        topics=[DummyTopic("t1", "s1", 1.0)],
        exams=[],
        papers=[],
        questions=[],
        learner_states=[DummyState("t1", 1.0, 0.70)],
        prerequisites_by_topic={},
        config=ScoringConfig(),
    )
    assert results[0].knowledge_gap == pytest.approx(0.30, abs=1e-3)
    assert results[0].overall_priority > 0

    segs = segment_pyq_questions(
        "1. State Nyquist sampling theorem. [4 marks]\n2. Derive the DTFT of x[n]. [12 marks]"
    )
    assert len(segs) == 2
    assert segs[0].marks == 4 and segs[0].cognitive_type == "definition"
    assert segs[1].marks == 12 and segs[1].cognitive_type == "application"


def test_ocr_image_extraction_tfidf_f1_and_grounded_study_aid(
    client: TestClient, tmp_path: Path
):
    from PIL import Image, ImageDraw
    from app.engines.document_pipeline import extract_document_pages
    from app.engines.ml_nlp import evaluate_topic_mapping_f1

    # 1. Verify TF-IDF + cosine similarity F1 on labelled engineering syllabus topics (PRD Section 10.1 & 17)
    class TopicStub:
        def __init__(self, id, unit_name, topic_name, description):
            self.id = id
            self.unit_name = unit_name
            self.topic_name = topic_name
            self.description = description

    eval_topics = [
        TopicStub("t-lap", "Unit 3", "Laplace & Transfer Functions", "Region of Convergence ROC pole-zero stability differential equations"),
        TopicStub("t-bcnf", "Unit 2", "Functional Dependencies & BCNF", "Canonical cover lossless join decomposition Boyce-Codd normal form"),
        TopicStub("t-clt", "Unit 4", "Central Limit Theorem & Hypothesis Testing", "Sample mean convergence z-test p-value confidence interval"),
    ]
    labelled = [
        ("Find the Region of Convergence ROC and pole-zero stability for H(s).", "t-lap"),
        ("Decompose R(A,B,C,D) into BCNF using canonical cover and lossless join.", "t-bcnf"),
        ("Apply the Central Limit Theorem to compute the p-value of the z-test.", "t-clt"),
    ]
    metrics = evaluate_topic_mapping_f1(eval_topics, labelled)
    assert metrics["accuracy"] == 1.0
    assert metrics["macro_f1"] == 1.0

    # 2. Generate a PNG image with readable printed text and run OCR via API upload
    img_path = tmp_path / "laplace_scan.png"
    img = Image.new("RGB", (1100, 260), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((30, 50), "Laplace Transform Region of Convergence ROC", fill="black", font_size=28)
    draw.text((30, 140), "Causal LTI system poles lie in left half s-plane", fill="black", font_size=28)
    img.save(img_path)

    extracted = extract_document_pages(img_path, "Scanned Notes")
    assert len(extracted.pages) == 1
    assert extracted.pages[0].method.startswith("ocr_")
    assert "laplace" in extracted.pages[0].text.lower()

    headers = _register_and_headers(client, "ocr@uni.edu")
    subj_id = client.post(
        "/api/v1/subjects",
        headers=headers,
        json={"code": "EC-302", "subject_name": "Signals & Systems"},
    ).json()["id"]
    topic_id = client.post(
        "/api/v1/syllabus/topics",
        headers=headers,
        json={
            "subject_id": subj_id,
            "topic_name": "Laplace & Transfer Functions",
            "description": "Region of Convergence ROC pole-zero stability",
        },
    ).json()["id"]

    with open(img_path, "rb") as f:
        up = client.post(
            "/api/v1/documents/upload",
            headers=headers,
            data={"subject_id": subj_id},
            files={"file": ("laplace_scan.png", f, "image/png")},
        )
    assert up.status_code == 202
    doc_id = up.json()["id"]

    pages_resp = client.get(f"/api/v1/documents/{doc_id}/pages", headers=headers)
    assert pages_resp.status_code == 200
    assert len(pages_resp.json()["pages"]) == 1
    assert pages_resp.json()["pages"][0]["extraction_method"].startswith("ocr_")

    # 3. Generate source-grounded notes from the OCR-extracted document
    aid_resp = client.post(
        f"/api/v1/syllabus/topics/{topic_id}/generate-study-aid", headers=headers
    )
    assert aid_resp.status_code == 200
    aid_json = aid_resp.json()
    assert aid_json["method"] == "extractive_tfidf"
    assert any(n["provenance"] == "uploaded_source" for n in aid_json["notes"])
    assert any("laplace_scan.png, p. 1" in n["citation"] for n in aid_json["notes"])


def test_bkt_tracer_and_profile_integration(client: TestClient):
    from app.engines.bkt import BKTParams, BayesianKnowledgeTracer

    tracer = BayesianKnowledgeTracer(BKTParams())
    preds, p_final = tracer.trace_sequence([(True, 0.0), (True, 1.0), (True, 2.0)])
    assert len(preds) == 3
    assert preds[-1] > preds[0]
    assert p_final > 0.70

    # Delayed gap decays mastery slightly vs immediate practice
    decayed = tracer.apply_elapsed_decay(p_final, 14.0)
    assert decayed < p_final

    headers = _register_and_headers(client, "bkt@uni.edu")
    client.post("/api/v1/syllabus/seed-demo", headers=headers)
    profile = client.get("/api/v1/cognitive-profile", headers=headers).json()
    assert all("bkt_mastery" in st for st in profile["topic_states"])


def test_two_column_pdf_nested_subquestions_and_edit_flow(
    client: TestClient, tmp_path: Path
):
    import fitz

    # Generate a real 2-column university exam PDF with running footer, OR block, and nested (a)/(b)(i)/(ii)
    pdf_path = tmp_path / "two_col_exam.pdf"
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)

    # Top centered exam title spanning columns
    page.insert_text((180, 40), "EC-302 End-Semester Examination 2025", fontsize=12)

    # Left column (x < 290): Q1(a), Q1(b)
    page.insert_text((40, 100), "Q1. (a) Define BIBO stability of an LTI", fontsize=10)
    page.insert_text((55, 115), "system using impulse response. [4 marks]", fontsize=10)
    page.insert_text((40, 150), "(b) Compute the graphical convolution", fontsize=10)
    page.insert_text((55, 165), "y(t) = u(t) * e^{-2t}u(t). [8 marks]", fontsize=10)

    # Right column (x > 310): OR + Q2(a) + Q2(b)(i), (ii)
    page.insert_text((330, 100), "OR", fontsize=10)
    page.insert_text((330, 125), "Q2. Consider Laplace transform F(s):", fontsize=10)
    page.insert_text((330, 145), "(a) Define Region of Convergence ROC. (5)", fontsize=10)
    page.insert_text((330, 175), "(b) Evaluate F(s) = (2s+1)/(s^2+3s+2):", fontsize=10)
    page.insert_text((345, 195), "(i) State Initial Value Theorem. [3 marks]", fontsize=10)
    page.insert_text((345, 215), "(ii) Find f(0+) and pole stability. [6 marks]", fontsize=10)

    # Running footer noise at bottom
    page.insert_text((280, 770), "Page 1 of 1", fontsize=9)
    doc.save(pdf_path)
    doc.close()

    headers = _register_and_headers(client, "twocol@uni.edu")
    subj_id = client.post(
        "/api/v1/subjects",
        headers=headers,
        json={"code": "EC-302", "subject_name": "Signals & Systems"},
    ).json()["id"]
    t_lti = client.post(
        "/api/v1/syllabus/topics",
        headers=headers,
        json={
            "subject_id": subj_id,
            "topic_name": "LTI Systems & Convolution",
            "description": "BIBO stability impulse response graphical convolution",
        },
    ).json()["id"]
    t_lap = client.post(
        "/api/v1/syllabus/topics",
        headers=headers,
        json={
            "subject_id": subj_id,
            "topic_name": "Laplace & Transfer Functions",
            "description": "Region of Convergence ROC initial value theorem pole stability",
        },
    ).json()["id"]

    with open(pdf_path, "rb") as f:
        up = client.post(
            "/api/v1/pyq/upload",
            headers=headers,
            data={"subject_id": subj_id, "examination_year": 2025, "total_marks": 100},
            files={"file": ("two_col_exam.pdf", f, "application/pdf")},
        )
    assert up.status_code == 201
    paper_id = up.json()["paper_id"]

    analysed = client.post(f"/api/v1/pyq/{paper_id}/analyse", headers=headers)
    assert analysed.status_code == 200
    # 5 leaf items: Q1(a), Q1(b), Q2(a), Q2(b)(i), Q2(b)(ii)
    assert analysed.json()["extracted_questions"] == 5

    boot = client.get("/api/v1/workspace/bootstrap", headers=headers).json()
    qs = boot["questions"]
    labels = [q["questionText"].split("]")[0] + "]" for q in qs]
    assert "[Q1(a)]" in labels
    assert "[Q1(b)]" in labels
    assert "[Q2(a)]" in labels
    assert "[Q2(b)(i)]" in labels
    assert "[Q2(b)(ii)]" in labels

    q2bi = next(q for q in qs if "[Q2(b)(i)]" in q["questionText"])
    assert q2bi["marks"] == 3
    # Inherited parent stem "Consider Laplace transform F(s)" maps Q2(b)(i) to Laplace!
    assert q2bi["topicMappings"][0]["topicId"] == t_lap

    q1a = next(q for q in qs if "[Q1(a)]" in q["questionText"])
    assert q1a["marks"] == 4
    assert q1a["topicMappings"][0]["topicId"] == t_lti

    # Verify user correction PATCH endpoint updates marks & text
    patched = client.patch(
        f"/api/v1/pyq/questions/{q1a['id']}",
        headers=headers,
        json={"question_text": "[Q1(a)] State and prove BIBO stability.", "marks": 6},
    )
    assert patched.status_code == 200
    assert patched.json()["marks"] == 6
