from functools import lru_cache
import hashlib
import math
import os
from pathlib import Path
import re

import chromadb
from chromadb.config import Settings as ChromaSettings
from langchain_chroma import Chroma
from langchain_core.documents import Document as LCDocument
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models.entities import Document, Subject, SyllabusTopic

COLLECTION_NAME = "cognitionos_notes"
EMBEDDING_DIM = 384


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z0-9]{2,}", text.lower())


def _hash_embed_text(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Deterministic 384-dim signed n-gram + token projection for offline/test fallback."""
    vec = [0.0] * dim
    tokens = _tokenize(text)
    if not tokens:
        vec[0] = 1.0
        return vec

    features: list[tuple[str, float]] = []
    for tok in tokens:
        features.append((f"w:{tok}", 1.5))
        padded = f"^{tok}$"
        for n in (3, 4):
            if len(padded) >= n:
                for i in range(len(padded) - n + 1):
                    features.append((f"c:{padded[i : i + n]}", 0.6))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class DeterministicHashEmbeddings(Embeddings):
    """Zero-dependency local embeddings used in tests or when ONNX weights are unavailable."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [_hash_embed_text(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return _hash_embed_text(text)


class CognitionEmbeddings(Embeddings):
    """Free local Chroma ONNX (all-MiniLM-L6-v2) embeddings with offline hash fallback."""

    def __init__(self) -> None:
        self._onnx_ef = None
        self._init_attempted = False
        self._fallback = DeterministicHashEmbeddings()

    def _get_onnx_ef(self):
        if self._init_attempted:
            return self._onnx_ef
        self._init_attempted = True
        if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("COGNITIONOS_HASH_EMBEDDINGS") == "1":
            self._onnx_ef = None
            return None
        try:
            from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

            ef = DefaultEmbeddingFunction()
            # Probe a short string once to confirm ONNX model weights are available locally
            _ = ef(["cognitionos"])
            self._onnx_ef = ef
        except Exception:
            self._onnx_ef = None
        return self._onnx_ef

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        ef = self._get_onnx_ef()
        if ef is not None:
            try:
                return [[float(x) for x in row] for row in ef(texts)]
            except Exception:
                pass
        return self._fallback.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        ef = self._get_onnx_ef()
        if ef is not None:
            try:
                return [float(x) for x in ef([text])[0]]
            except Exception:
                pass
        return self._fallback.embed_query(text)


@lru_cache(maxsize=4)
def _get_chroma_client(persist_dir_str: str) -> chromadb.PersistentClient:
    Path(persist_dir_str).mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(
        path=persist_dir_str,
        settings=ChromaSettings(anonymized_telemetry=False),
    )


@lru_cache(maxsize=1)
def _get_embeddings() -> CognitionEmbeddings:
    return CognitionEmbeddings()


def get_vector_store(persist_dir: Path | None = None) -> Chroma:
    """Return a LangChain Chroma vector store backed by a persistent local Chroma client."""
    target_dir = (persist_dir or settings.chroma_persist_dir).resolve()
    client = _get_chroma_client(str(target_dir))
    return Chroma(
        client=client,
        collection_name=COLLECTION_NAME,
        embedding_function=_get_embeddings(),
    )


def _subject_where(user_id: str, subject_id: str) -> dict:
    return {"$and": [{"user_id": user_id}, {"subject_id": subject_id}]}


def count_subject_vectors(user_id: str, subject_id: str, persist_dir: Path | None = None) -> int:
    store = get_vector_store(persist_dir)
    res = store._collection.get(where=_subject_where(user_id, subject_id), include=[])
    return len(res.get("ids") or [])


def count_user_vectors(user_id: str, persist_dir: Path | None = None) -> int:
    store = get_vector_store(persist_dir)
    res = store._collection.get(where={"user_id": user_id}, include=[])
    return len(res.get("ids") or [])


def delete_user_vectors(user_id: str, persist_dir: Path | None = None) -> None:
    store = get_vector_store(persist_dir)
    try:
        store._collection.delete(where={"user_id": user_id})
    except Exception:
        pass


def delete_subject_vectors(user_id: str, subject_id: str, persist_dir: Path | None = None) -> None:
    store = get_vector_store(persist_dir)
    try:
        store._collection.delete(where=_subject_where(user_id, subject_id))
    except Exception:
        pass


def sync_subject_knowledge_base(
    db: Session,
    *,
    user_id: str,
    subject_id: str,
    persist_dir: Path | None = None,
) -> dict[str, int]:
    """
    Chunk and upsert all uploaded DocumentPage records and uploaded-source topic notes
    for a user's subject into Chroma with strict user_id + subject_id metadata.
    """
    subject = db.scalar(
        select(Subject).where(Subject.id == subject_id, Subject.user_id == user_id)
    )
    if subject is None:
        return {"indexed_chunks": 0, "subject_chunk_count": 0}

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=750,
        chunk_overlap=120,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    lc_docs: list[LCDocument] = []
    chunk_ids: list[str] = []

    documents = list(
        db.scalars(
            select(Document)
            .where(Document.subject_id == subject_id)
            .options(selectinload(Document.pages))
        ).all()
    )
    for doc in documents:
        for page in sorted(doc.pages, key=lambda p: p.page_number):
            text = (page.extracted_text or "").strip()
            if not text:
                continue
            pieces = splitter.split_text(text)
            citation = f"{doc.file_name}, p. {page.page_number}"
            for idx, piece in enumerate(pieces):
                chunk_id = f"{user_id}:doc:{doc.id}:p{page.page_number}:c{idx}"
                chunk_ids.append(chunk_id)
                lc_docs.append(
                    LCDocument(
                        page_content=piece,
                        metadata={
                            "user_id": user_id,
                            "subject_id": subject_id,
                            "subject_name": subject.subject_name,
                            "document_id": doc.id,
                            "file_name": doc.file_name,
                            "page_number": int(page.page_number),
                            "topic_id": "",
                            "topic_name": "",
                            "source_kind": "uploaded_document",
                            "citation": citation,
                        },
                    )
                )

    topics = list(
        db.scalars(select(SyllabusTopic).where(SyllabusTopic.subject_id == subject_id)).all()
    )
    for topic in topics:
        for idx, note in enumerate(topic.summary_notes or []):
            if note.get("provenance") != "uploaded_source":
                continue
            note_text = str(note.get("text") or "").strip()
            if not note_text:
                continue
            citation = str(note.get("citation") or f"{topic.topic_name} (Uploaded Note)")
            file_name = citation.split(",")[0].strip() if "," in citation else citation
            chunk_id = f"{user_id}:note:{topic.id}:n{idx}"
            chunk_ids.append(chunk_id)
            lc_docs.append(
                LCDocument(
                    page_content=f"[{topic.topic_name}] {note_text}",
                    metadata={
                        "user_id": user_id,
                        "subject_id": subject_id,
                        "subject_name": subject.subject_name,
                        "document_id": "",
                        "file_name": file_name,
                        "page_number": 0,
                        "topic_id": topic.id,
                        "topic_name": topic.topic_name,
                        "source_kind": "topic_note",
                        "citation": citation,
                    },
                )
            )

    store = get_vector_store(persist_dir)
    if lc_docs:
        store.add_documents(documents=lc_docs, ids=chunk_ids)

    return {
        "indexed_chunks": len(lc_docs),
        "subject_chunk_count": count_subject_vectors(user_id, subject_id, persist_dir),
    }


def _lexical_overlap_score(query: str, text: str, topic_name: str | None = None) -> float:
    q_tokens = set(_tokenize(query))
    if topic_name:
        q_tokens.update(_tokenize(topic_name))
    if not q_tokens:
        return 0.0
    t_tokens = set(_tokenize(text))
    if not t_tokens:
        return 0.0
    overlap = len(q_tokens & t_tokens)
    return min(1.0, overlap / max(1, min(len(q_tokens), 6)))


def hybrid_retrieve_subject_chunks(
    *,
    user_id: str,
    subject_id: str,
    query: str,
    k: int = 5,
    topic_name: str | None = None,
    persist_dir: Path | None = None,
) -> list[dict]:
    """
    Perform scoped hybrid retrieval (Chroma dense similarity + lexical overlap reranking)
    strictly filtered to (user_id, subject_id).
    """
    store = get_vector_store(persist_dir)
    where_filter = _subject_where(user_id, subject_id)
    existing = store._collection.get(where=where_filter, include=[])
    total = len(existing.get("ids") or [])
    if total == 0:
        return []

    fetch_k = min(max(k * 3, 10), total)
    results = store.similarity_search_with_score(
        query,
        k=fetch_k,
        filter=where_filter,
    )

    ranked: list[dict] = []
    for doc, raw_dist in results:
        meta = doc.metadata or {}
        # Chroma returns L2/cosine distance (lower is closer); convert smoothly into (0, 1]
        semantic_score = 1.0 / (1.0 + max(0.0, float(raw_dist)))
        lex_score = _lexical_overlap_score(query, doc.page_content, topic_name=topic_name)
        topic_boost = (
            0.12
            if topic_name and meta.get("topic_name") and meta.get("topic_name") == topic_name
            else 0.0
        )
        hybrid_score = round(min(1.0, 0.55 * semantic_score + 0.45 * lex_score + topic_boost), 4)
        ranked.append(
            {
                "text": doc.page_content,
                "citation": meta.get("citation") or meta.get("file_name") or "Uploaded Source",
                "file_name": meta.get("file_name") or "Uploaded Source",
                "page_number": int(meta.get("page_number") or 0),
                "topic_id": meta.get("topic_id") or None,
                "topic_name": meta.get("topic_name") or None,
                "source_kind": meta.get("source_kind") or "uploaded_document",
                "semantic_score": round(semantic_score, 4),
                "lexical_score": round(lex_score, 4),
                "hybrid_score": hybrid_score,
            }
        )

    ranked.sort(key=lambda item: item["hybrid_score"], reverse=True)
    return ranked[:k]
