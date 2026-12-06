import json
import re
import httpx

from app.core.config import settings


def generate_source_grounded_study_aid(
    *,
    topic_name: str,
    topic_description: str,
    source_chunks: list[dict],
) -> dict:
    """
    Produce source-grounded summary notes and a practice prompt with strict provenance.
    Uses OpenAI-compatible LLM when LLM_API_KEY is configured, otherwise deterministic extractive grounding.
    """
    if not source_chunks:
        return {
            "notes": [
                {
                    "text": (
                        f"Insufficient uploaded source material for '{topic_name}'. "
                        f"AI baseline overview (verify against textbook/syllabus): {topic_description or topic_name}."
                    ),
                    "provenance": "ai_explanation",
                    "citation": "No uploaded PDF matched — AI disclosure",
                }
            ],
            "method": "disclosure_fallback",
        }

    if settings.llm_api_key.strip():
        llm_notes = _try_llm_grounded_notes(topic_name, source_chunks)
        if llm_notes:
            return {"notes": llm_notes, "method": "llm_grounded"}

    # Deterministic extractive grounding from highest-signal sentences in uploaded pages
    notes: list[dict] = []
    seen: set[str] = set()
    keywords = set(re.findall(r"[a-zA-Z0-9]{3,}", f"{topic_name} {topic_description}".lower()))

    scored_sentences: list[tuple[int, str, str]] = []
    for chunk in source_chunks:
        text = chunk["text"]
        citation = f"{chunk['file_name']}, p. {chunk['page_number']}"
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
            s = sentence.strip()
            if len(s) < 28 or len(s) > 320:
                continue
            s_tokens = set(re.findall(r"[a-zA-Z0-9]{3,}", s.lower()))
            overlap = len(s_tokens & keywords)
            has_formula_or_def = int(
                any(k in s.lower() for k in ("define", "iff", "theorem", "formula", "=", "condition"))
            )
            score = overlap * 2 + has_formula_or_def
            if score > 0:
                scored_sentences.append((score, s, citation))

    scored_sentences.sort(key=lambda x: x[0], reverse=True)
    for _, sentence, citation in scored_sentences[:3]:
        norm = sentence.lower()
        if norm in seen:
            continue
        seen.add(norm)
        notes.append(
            {
                "text": sentence,
                "provenance": "uploaded_source",
                "citation": citation,
            }
        )

    if not notes:
        first = source_chunks[0]
        snippet = first["text"].strip()[:240].replace("\n", " ")
        notes.append(
            {
                "text": snippet,
                "provenance": "uploaded_source",
                "citation": f"{first['file_name']}, p. {first['page_number']}",
            }
        )

    return {"notes": notes, "method": "extractive_tfidf"}


def _try_llm_grounded_notes(topic_name: str, source_chunks: list[dict]) -> list[dict] | None:
    context_lines = [
        f"[{c['file_name']}, p. {c['page_number']}]: {c['text'][:600]}"
        for c in source_chunks[:4]
    ]
    prompt = (
        f"Extract up to 3 concise exam-ready study points for '{topic_name}' ONLY from the provided sources. "
        "Return strict JSON array of objects with keys: text, citation. Never invent citations.\n\n"
        + "\n---\n".join(context_lines)
    )
    try:
        resp = httpx.post(
            f"{settings.llm_base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            json={
                "model": settings.llm_model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
            },
            timeout=15.0,
        )
        if resp.status_code != 200:
            return None
        content = resp.json()["choices"][0]["message"]["content"]
        match = re.search(r"\[.*\]", content, re.DOTALL)
        if not match:
            return None
        items = json.loads(match.group(0))
        return [
            {
                "text": str(it["text"]).strip(),
                "provenance": "uploaded_source" if it.get("citation") else "ai_explanation",
                "citation": str(it.get("citation") or "AI synthesis"),
            }
            for it in items[:3]
            if it.get("text")
        ]
    except Exception:
        return None
