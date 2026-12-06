import json
import os
import re
from typing import Any, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import END, StateGraph
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.core.config import settings
from app.engines.vector_store import (
    count_subject_vectors,
    hybrid_retrieve_subject_chunks,
    sync_subject_knowledge_base,
)


class RagGraphState(TypedDict):
    question: str
    user_id: str
    subject_id: str
    subject_name: str
    topic_name: str | None
    mastery_probability: float | None
    allow_web_fallback: bool
    chat_history: list[dict[str, str]]
    retrieved_chunks: list[dict[str, Any]]
    relevant_chunks: list[dict[str, Any]]
    retrieval_grade: str
    rewritten_query: str
    web_results: list[dict[str, Any]]
    answer: str
    provenance: str
    citations: list[dict[str, Any]]
    used_web_fallback: bool
    llm_provider: str
    trace_steps: list[str]


def get_configured_llm_status() -> dict[str, Any]:
    """Inspect configured free/compatible LLM and Tavily credentials without exposing secrets."""
    provider = (settings.llm_provider or "auto").strip().lower()
    has_groq = bool(settings.groq_api_key.strip())
    has_gemini = bool(settings.gemini_api_key.strip())
    has_openai = bool(settings.llm_api_key.strip())

    active_provider = "extractive_fallback"
    active_model = "local-extractive"

    if provider == "groq" and has_groq:
        active_provider, active_model = "groq", settings.groq_model
    elif provider == "gemini" and has_gemini:
        active_provider, active_model = "gemini", settings.gemini_model
    elif provider == "openai" and has_openai:
        active_provider, active_model = "openai", settings.llm_model
    elif provider == "auto":
        if has_groq:
            active_provider, active_model = "groq", settings.groq_model
        elif has_gemini:
            active_provider, active_model = "gemini", settings.gemini_model
        elif has_openai:
            active_provider, active_model = "openai", settings.llm_model

    return {
        "llm_provider": active_provider,
        "llm_model": active_model,
        "llm_configured": active_provider != "extractive_fallback",
        "tavily_configured": bool(settings.tavily_api_key.strip()),
    }


def _build_chat_model():
    status = get_configured_llm_status()
    provider = status["llm_provider"]
    try:
        if provider == "groq":
            from langchain_groq import ChatGroq

            return (
                ChatGroq(
                    model=settings.groq_model,
                    api_key=SecretStr(settings.groq_api_key.strip()),
                    temperature=0.15,
                    max_tokens=900,
                ),
                f"groq:{settings.groq_model}",
            )
        if provider == "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI

            return (
                ChatGoogleGenerativeAI(
                    model=settings.gemini_model,
                    google_api_key=settings.gemini_api_key.strip(),
                    temperature=0.15,
                    max_output_tokens=900,
                ),
                f"gemini:{settings.gemini_model}",
            )
        if provider == "openai":
            from langchain_openai import ChatOpenAI

            return (
                ChatOpenAI(
                    model=settings.llm_model,
                    api_key=SecretStr(settings.llm_api_key.strip()),
                    base_url=settings.llm_base_url.strip(),
                    temperature=0.15,
                    max_tokens=900,
                ),
                f"openai:{settings.llm_model}",
            )
    except Exception:
        pass
    return None, "extractive_fallback"


def _run_tavily_search(query: str, max_results: int = 3) -> list[dict[str, Any]]:
    """Execute Tavily web search via langchain-tavily when TAVILY_API_KEY is configured."""
    api_key = settings.tavily_api_key.strip() or os.environ.get("TAVILY_API_KEY", "").strip()
    if not api_key:
        return []
    try:
        from langchain_tavily import TavilySearch
        from langchain_tavily._utilities import TavilySearchAPIWrapper

        wrapper = TavilySearchAPIWrapper(tavily_api_key=SecretStr(api_key))
        tool = TavilySearch(max_results=max_results, api_wrapper=wrapper, search_depth="basic")
        raw = tool.invoke({"query": query})
        results_list = raw.get("results", []) if isinstance(raw, dict) else raw
        if not isinstance(results_list, list):
            return []
        cleaned: list[dict[str, Any]] = []
        for item in results_list[:max_results]:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            title = str(item.get("title") or url or "Web Result").strip()
            content = str(item.get("content") or "").strip()
            if content:
                cleaned.append({"title": title, "url": url, "snippet": content[:600]})
        return cleaned
    except Exception:
        return []


def _heuristic_relevant_chunks(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        c
        for c in chunks
        if c.get("lexical_score", 0.0) >= 0.22 and c.get("hybrid_score", 0.0) >= 0.35
    ]


def _extract_json_obj(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _mastery_instruction(mastery_probability: float | None) -> str:
    if mastery_probability is None:
        return "Provide a clear, structured university-level explanation."
    pct = round(mastery_probability * 100)
    if mastery_probability < 0.45:
        return (
            f"Student mastery on this topic is foundational ({pct}%). "
            "Start with intuitive core concepts, define symbols clearly, and walk through step-by-step."
        )
    if mastery_probability < 0.75:
        return (
            f"Student mastery on this topic is developing ({pct}%). "
            "Emphasize exam-ready rules, common pitfalls, and clear derivation/application steps."
        )
    return (
        f"Student mastery on this topic is strong ({pct}%). "
        "Keep the explanation concise, high-yield, and highlight subtle edge cases."
    )


def _node_retrieve_notes(state: RagGraphState) -> dict[str, Any]:
    chunks = hybrid_retrieve_subject_chunks(
        user_id=state["user_id"],
        subject_id=state["subject_id"],
        query=state["question"],
        k=5,
        topic_name=state.get("topic_name"),
    )
    steps = [*state["trace_steps"], f"retrieve_notes ({len(chunks)} chunks)"]
    return {"retrieved_chunks": chunks, "trace_steps": steps}


def _node_grade_relevance(state: RagGraphState) -> dict[str, Any]:
    chunks = state["retrieved_chunks"]
    if not chunks:
        return {
            "relevant_chunks": [],
            "retrieval_grade": "insufficient",
            "trace_steps": [*state["trace_steps"], "grade_relevance -> insufficient (0 chunks)"],
        }

    llm, provider_label = _build_chat_model()
    if llm is not None:
        try:
            numbered = "\n".join(
                f"[{i}] ({c['citation']}) {c['text'][:450]}" for i, c in enumerate(chunks[:4])
            )
            prompt = (
                "You are grading whether retrieved course notes contain enough information to answer "
                "a student's question accurately.\n"
                f"Subject: {state['subject_name']}\n"
                f"Question: {state['question']}\n\n"
                f"Retrieved chunks:\n{numbered}\n\n"
                'Return strict JSON only: {"relevant": true|false, "keep_indices": [0, ...]}'
            )
            resp = llm.invoke([HumanMessage(content=prompt)])
            parsed = _extract_json_obj(str(resp.content))
            if parsed is not None:
                is_rel = bool(parsed.get("relevant"))
                indices = [
                    i
                    for i in (parsed.get("keep_indices") or [])
                    if isinstance(i, int) and 0 <= i < len(chunks)
                ]
                kept = [chunks[i] for i in indices] if indices else (chunks[:3] if is_rel else [])
                grade = "relevant" if (is_rel and kept) else "insufficient"
                return {
                    "relevant_chunks": kept,
                    "retrieval_grade": grade,
                    "llm_provider": provider_label,
                    "trace_steps": [*state["trace_steps"], f"grade_relevance ({provider_label}) -> {grade}"],
                }
        except Exception:
            pass

    kept = _heuristic_relevant_chunks(chunks)
    grade = "relevant" if kept else "insufficient"
    return {
        "relevant_chunks": kept,
        "retrieval_grade": grade,
        "trace_steps": [*state["trace_steps"], f"grade_relevance (hybrid_score) -> {grade}"],
    }


def _route_after_grading(state: RagGraphState) -> str:
    if state["retrieval_grade"] == "relevant":
        return "generate_answer"
    if state["allow_web_fallback"]:
        return "rewrite_and_web_search"
    return "generate_answer"


def _node_rewrite_and_web_search(state: RagGraphState) -> dict[str, Any]:
    topic_ctx = f" {state['topic_name']}" if state.get("topic_name") else ""
    base_query = f"{state['subject_name']}{topic_ctx} {state['question']}".strip()
    rewritten = base_query

    llm, _ = _build_chat_model()
    if llm is not None:
        try:
            prompt = (
                "Rewrite the student's question into a focused 6-12 word academic search query "
                f"for subject '{state['subject_name']}'. Return ONLY the query string.\n"
                f"Question: {state['question']}"
            )
            resp = llm.invoke([HumanMessage(content=prompt)])
            candidate = str(resp.content).strip().strip('"')
            if 4 <= len(candidate) <= 140:
                rewritten = candidate
        except Exception:
            pass

    web_results = _run_tavily_search(rewritten, max_results=3)
    if settings.tavily_api_key.strip() or os.environ.get("TAVILY_API_KEY", "").strip():
        step_msg = f"tavily_search ({len(web_results)} results)"
    else:
        step_msg = "tavily_search (skipped: TAVILY_API_KEY not set)"

    return {
        "rewritten_query": rewritten,
        "web_results": web_results,
        "used_web_fallback": bool(web_results),
        "trace_steps": [*state["trace_steps"], f"rewrite_query -> {rewritten[:60]}", step_msg],
    }


def _node_generate_answer(state: RagGraphState) -> dict[str, Any]:
    relevant = state["relevant_chunks"]
    partial_notes = relevant if relevant else state["retrieved_chunks"][:2]
    web_results = state["web_results"]
    used_web = bool(web_results)

    if relevant and not used_web:
        provenance = "uploaded_source"
        notes_for_context = relevant
    elif web_results and state["retrieved_chunks"] and state["retrieved_chunks"][0].get("hybrid_score", 0) >= 0.3:
        provenance = "hybrid_notes_and_web"
        notes_for_context = partial_notes
    elif web_results:
        provenance = "web_fallback"
        notes_for_context = []
    else:
        provenance = "ai_explanation"
        notes_for_context = []

    citations: list[dict[str, Any]] = []
    for c in notes_for_context:
        citations.append(
            {
                "kind": "uploaded_note",
                "label": c["citation"],
                "snippet": c["text"][:220],
                "score": c["hybrid_score"],
                "url": None,
            }
        )
    for w in web_results:
        citations.append(
            {
                "kind": "web_result",
                "label": w["title"],
                "snippet": w["snippet"][:220],
                "score": None,
                "url": w["url"],
            }
        )

    llm, provider_label = _build_chat_model()
    if llm is not None and (notes_for_context or web_results):
        try:
            system_prompt = (
                "You are CognitionOS Study Copilot, a grounded academic tutor.\n"
                f"Subject: {state['subject_name']}\n"
                f"{_mastery_instruction(state.get('mastery_probability'))}\n"
                "Rules:\n"
                "1. Ground every factual claim in the provided context and cite sources inline like [File, p. X] or [Web: Title].\n"
                "2. If answering from Web Results because uploaded course notes lacked coverage, explicitly say so at the top.\n"
                "3. Never fabricate citations or page numbers."
            )
            messages: list[Any] = [SystemMessage(content=system_prompt)]
            for turn in state.get("chat_history", [])[-4:]:
                role = turn.get("role")
                content = str(turn.get("content") or "").strip()
                if not content:
                    continue
                if role == "user":
                    messages.append(HumanMessage(content=content))
                elif role == "assistant":
                    messages.append(AIMessage(content=content))

            context_blocks: list[str] = []
            if notes_for_context:
                notes_txt = "\n".join(
                    f"- [{c['citation']}]: {c['text']}" for c in notes_for_context
                )
                context_blocks.append(f"Uploaded Course Notes:\n{notes_txt}")
            if web_results:
                web_txt = "\n".join(
                    f"- [Web: {w['title']}]({w['url']}): {w['snippet']}" for w in web_results
                )
                context_blocks.append(f"Tavily Web Search Results (External Fallback):\n{web_txt}")

            user_msg = (
                f"Question: {state['question']}\n\n"
                + "\n\n".join(context_blocks)
            )
            messages.append(HumanMessage(content=user_msg))
            resp = llm.invoke(messages)
            answer_text = str(resp.content).strip()
            if answer_text:
                return {
                    "answer": answer_text,
                    "provenance": provenance,
                    "citations": citations,
                    "used_web_fallback": used_web,
                    "llm_provider": provider_label,
                    "trace_steps": [*state["trace_steps"], f"generate_answer ({provider_label})"],
                }
        except Exception:
            pass

    # Deterministic grounded synthesis when no free LLM key is configured yet
    lines: list[str] = []
    if notes_for_context:
        lines.append(f"**From your uploaded {state['subject_name']} notes:**")
        for c in notes_for_context[:3]:
            lines.append(f"- {c['text'].strip()} *([{c['citation']}])*")
    if web_results:
        if lines:
            lines.append("")
        lines.append("**Not fully covered in your uploaded notes — Tavily Web Fallback:**")
        for w in web_results[:3]:
            lines.append(f"- **{w['title']}**: {w['snippet']} ([source]({w['url']}))")
    if not lines:
        if state["allow_web_fallback"] and not settings.tavily_api_key.strip():
            lines.append(
                f"Your uploaded notes for **{state['subject_name']}** don't cover \"{state['question']}\" yet, "
                "and `TAVILY_API_KEY` is not set for live web fallback."
            )
        else:
            lines.append(
                f"No matching passages were found in your uploaded **{state['subject_name']}** materials for \"{state['question']}\"."
            )
        lines.append(
            "\nUpload relevant PDFs/notes in **Subjects, Docs & PYQs**, or add a free `GROQ_API_KEY` / `GEMINI_API_KEY` and `TAVILY_API_KEY` in `backend/.env`."
        )

    return {
        "answer": "\n".join(lines),
        "provenance": provenance,
        "citations": citations,
        "used_web_fallback": used_web,
        "llm_provider": "extractive_fallback",
        "trace_steps": [*state["trace_steps"], "generate_answer (extractive_fallback)"],
    }


def build_rag_graph():
    workflow = StateGraph(RagGraphState)
    workflow.add_node("retrieve_notes", _node_retrieve_notes)
    workflow.add_node("grade_relevance", _node_grade_relevance)
    workflow.add_node("rewrite_and_web_search", _node_rewrite_and_web_search)
    workflow.add_node("generate_answer", _node_generate_answer)

    workflow.set_entry_point("retrieve_notes")
    workflow.add_edge("retrieve_notes", "grade_relevance")
    workflow.add_conditional_edges(
        "grade_relevance",
        _route_after_grading,
        {
            "generate_answer": "generate_answer",
            "rewrite_and_web_search": "rewrite_and_web_search",
        },
    )
    workflow.add_edge("rewrite_and_web_search", "generate_answer")
    workflow.add_edge("generate_answer", END)
    return workflow.compile()


_RAG_GRAPH = build_rag_graph()


def run_course_rag_copilot(
    db: Session,
    *,
    user_id: str,
    subject_id: str,
    subject_name: str,
    question: str,
    topic_name: str | None = None,
    mastery_probability: float | None = None,
    allow_web_fallback: bool = True,
    chat_history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Ensure the user's subject knowledge base is synced in Chroma and execute the LangGraph RAG pipeline."""
    sync_stats = sync_subject_knowledge_base(db, user_id=user_id, subject_id=subject_id)
    initial_state: RagGraphState = {
        "question": question,
        "user_id": user_id,
        "subject_id": subject_id,
        "subject_name": subject_name,
        "topic_name": topic_name,
        "mastery_probability": mastery_probability,
        "allow_web_fallback": allow_web_fallback,
        "chat_history": chat_history or [],
        "retrieved_chunks": [],
        "relevant_chunks": [],
        "retrieval_grade": "insufficient",
        "rewritten_query": "",
        "web_results": [],
        "answer": "",
        "provenance": "ai_explanation",
        "citations": [],
        "used_web_fallback": False,
        "llm_provider": get_configured_llm_status()["llm_provider"],
        "trace_steps": [f"sync_chroma ({sync_stats['subject_chunk_count']} chunks)"],
    }
    final_state = _RAG_GRAPH.invoke(initial_state)
    return {
        "answer": final_state["answer"],
        "provenance": final_state["provenance"],
        "citations": final_state["citations"],
        "used_web_fallback": final_state["used_web_fallback"],
        "llm_provider": final_state["llm_provider"],
        "trace_steps": final_state["trace_steps"],
        "indexed_chunk_count": count_subject_vectors(user_id, subject_id),
    }
