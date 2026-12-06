from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.engines import rag_pipeline, vector_store
from app.main import app
from app.models.entities import Document, DocumentPage, Subject, SyllabusTopic, User


@pytest.fixture()
def rag_db_and_chroma(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "rag_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    chroma_dir = tmp_path / "chroma_test"
    monkeypatch.setattr(settings, "chroma_persist_dir", chroma_dir)
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "tavily_api_key", "")
    vector_store._get_chroma_client.cache_clear()

    yield SessionLocal, chroma_dir

    vector_store._get_chroma_client.cache_clear()
    engine.dispose()


def test_chroma_sync_isolation_and_hybrid_retrieval(rag_db_and_chroma):
    SessionLocal, _ = rag_db_and_chroma
    with SessionLocal() as db:
        user_a = User(email="alice@uni.edu", full_name="Alice", password_hash="x")
        user_b = User(email="bob@uni.edu", full_name="Bob", password_hash="x")
        db.add_all([user_a, user_b])
        db.flush()

        subj_a = Subject(user_id=user_a.id, code="EC-302", subject_name="Signals & Systems")
        subj_b = Subject(user_id=user_b.id, code="CS-304", subject_name="DBMS")
        db.add_all([subj_a, subj_b])
        db.flush()

        doc_a = Document(
            subject_id=subj_a.id,
            file_name="Lecture_02_LTI.pdf",
            file_type="PDF",
            storage_path="Lecture_02_LTI.pdf",
            processing_status="clean_text",
            page_count=1,
        )
        doc_b = Document(
            subject_id=subj_b.id,
            file_name="DBMS_Secret.pdf",
            file_type="PDF",
            storage_path="DBMS_Secret.pdf",
            processing_status="clean_text",
            page_count=1,
        )
        db.add_all([doc_a, doc_b])
        db.flush()

        db.add_all(
            [
                DocumentPage(
                    document_id=doc_a.id,
                    page_number=11,
                    extracted_text=(
                        "An LTI system is BIBO stable if and only if its impulse response "
                        "h(t) is absolutely integrable over all time."
                    ),
                    extraction_method="pymupdf",
                ),
                DocumentPage(
                    document_id=doc_b.id,
                    page_number=4,
                    extracted_text="BCNF requires every determinant in a relation to be a superkey.",
                    extraction_method="pymupdf",
                ),
            ]
        )
        db.commit()

        stats_a = vector_store.sync_subject_knowledge_base(
            db, user_id=user_a.id, subject_id=subj_a.id
        )
        stats_b = vector_store.sync_subject_knowledge_base(
            db, user_id=user_b.id, subject_id=subj_b.id
        )
        assert stats_a["subject_chunk_count"] >= 1
        assert stats_b["subject_chunk_count"] >= 1

        # Alice querying about BCNF must NOT retrieve Bob's DBMS document
        alice_results = vector_store.hybrid_retrieve_subject_chunks(
            user_id=user_a.id,
            subject_id=subj_a.id,
            query="What is BIBO stability for an LTI impulse response?",
            k=3,
        )
        assert len(alice_results) == 1
        assert alice_results[0]["citation"] == "Lecture_02_LTI.pdf, p. 11"

        cross_leak = vector_store.hybrid_retrieve_subject_chunks(
            user_id=user_a.id,
            subject_id=subj_a.id,
            query="BCNF superkey determinant",
            k=3,
        )
        assert all("DBMS_Secret.pdf" not in r["citation"] for r in cross_leak)


def test_langgraph_notes_hit_and_tavily_web_fallback(rag_db_and_chroma, monkeypatch: pytest.MonkeyPatch):
    SessionLocal, _ = rag_db_and_chroma
    with SessionLocal() as db:
        user = User(email="student@uni.edu", full_name="Student", password_hash="x")
        db.add(user)
        db.flush()

        subj = Subject(user_id=user.id, code="CS-304", subject_name="Database Management Systems")
        db.add(subj)
        db.flush()

        topic = SyllabusTopic(
            subject_id=subj.id,
            unit_name="Unit 2",
            topic_name="Normalization & BCNF",
            description="Functional dependencies and normal forms.",
            coverage_status="covered",
            summary_notes=[
                {
                    "text": "BCNF eliminates all transitive and partial dependencies where a non-superkey determines an attribute.",
                    "provenance": "uploaded_source",
                    "citation": "DBMS_Norm_Notes.pdf, p. 7",
                }
            ],
        )
        db.add(topic)
        db.commit()

        # 1. Question covered by uploaded notes -> skips web fallback
        res_notes = rag_pipeline.run_course_rag_copilot(
            db,
            user_id=user.id,
            subject_id=subj.id,
            subject_name=subj.subject_name,
            question="How does BCNF handle non-superkey dependencies?",
            topic_name=topic.topic_name,
            mastery_probability=0.35,
            allow_web_fallback=True,
        )
        assert res_notes["provenance"] == "uploaded_source"
        assert res_notes["used_web_fallback"] is False
        assert any(c["label"] == "DBMS_Norm_Notes.pdf, p. 7" for c in res_notes["citations"])

        # 2. Question NOT in notes -> routes through Tavily fallback when enabled
        called_queries: list[str] = []

        def fake_tavily(query: str, max_results: int = 3):
            called_queries.append(query)
            return [
                {
                    "title": "PostgreSQL MVCC Documentation",
                    "url": "https://www.postgresql.org/docs/current/mvcc.html",
                    "snippet": "Multi-Version Concurrency Control maintains data consistency without read locks.",
                }
            ]

        monkeypatch.setattr(rag_pipeline, "_run_tavily_search", fake_tavily)

        res_web = rag_pipeline.run_course_rag_copilot(
            db,
            user_id=user.id,
            subject_id=subj.id,
            subject_name=subj.subject_name,
            question="Explain PostgreSQL MVCC vacuum freeze visibility map",
            allow_web_fallback=True,
        )
        assert len(called_queries) == 1
        assert res_web["used_web_fallback"] is True
        assert res_web["provenance"] in {"web_fallback", "hybrid_notes_and_web"}
        assert any(c["kind"] == "web_result" for c in res_web["citations"])

        # 3. Same gap with allow_web_fallback=False -> does NOT call Tavily
        called_queries.clear()
        res_no_web = rag_pipeline.run_course_rag_copilot(
            db,
            user_id=user.id,
            subject_id=subj.id,
            subject_name=subj.subject_name,
            question="Explain PostgreSQL MVCC vacuum freeze visibility map",
            allow_web_fallback=False,
        )
        assert called_queries == []
        assert res_no_web["used_web_fallback"] is False
        assert res_no_web["provenance"] == "ai_explanation"


def test_rag_api_endpoints_and_user_isolation(rag_db_and_chroma, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    SessionLocal, _ = rag_db_and_chroma

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr("app.api.routers.documents.SessionLocal", SessionLocal)
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")

    try:
        with TestClient(app) as client:
            reg_a = client.post(
                "/api/v1/auth/register",
                json={"email": "raguser@uni.edu", "password": "Secret123!", "full_name": "Rag User"},
            )
            assert reg_a.status_code == 201
            headers_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}

            reg_b = client.post(
                "/api/v1/auth/register",
                json={"email": "other@uni.edu", "password": "Secret123!", "full_name": "Other"},
            )
            headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

            seed_resp = client.post("/api/v1/syllabus/seed-demo", headers=headers_a)
            assert seed_resp.status_code == 201

            subjects = client.get("/api/v1/subjects", headers=headers_a).json()
            sig_subj = next(s for s in subjects if "Signals" in s["subject_name"])

            status_resp = client.get(f"/api/v1/rag/status?subject_id={sig_subj['id']}", headers=headers_a)
            assert status_resp.status_code == 200
            status_data = status_resp.json()
            assert status_data["chroma_ready"] is True
            assert status_data["indexed_chunk_count"] >= 1

            ask_resp = client.post(
                "/api/v1/rag/ask",
                headers=headers_a,
                json={
                    "subject_id": sig_subj["id"],
                    "question": "When is an LTI system BIBO stable?",
                    "allow_web_fallback": False,
                },
            )
            assert ask_resp.status_code == 200
            ask_data = ask_resp.json()
            assert ask_data["provenance"] == "uploaded_source"
            assert "Lecture_02_LTI_Systems.pdf" in ask_data["answer"]

            # User B cannot query User A's subject
            forbidden = client.post(
                "/api/v1/rag/ask",
                headers=headers_b,
                json={"subject_id": sig_subj["id"], "question": "What is BIBO?"},
            )
            assert forbidden.status_code == 404
    finally:
        app.dependency_overrides.clear()
