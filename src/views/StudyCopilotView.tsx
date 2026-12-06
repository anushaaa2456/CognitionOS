import React, { useEffect, useMemo, useState } from 'react';
import {
  BookOpen,
  Bot,
  Database,
  ExternalLink,
  Globe,
  RefreshCw,
  Send,
  Sparkles,
  Workflow,
} from 'lucide-react';
import { apiAskRag, apiFetchRagStatus, apiReindexRag } from '../api/client';
import { useCognition } from '../state/CognitionContext';
import { RagCitation, RagProvenance, RagStatusResponse } from '../types/cognition';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  provenance?: RagProvenance;
  citations?: RagCitation[];
  traceSteps?: string[];
  llmProvider?: string;
  usedWebFallback?: boolean;
}

const PROVENANCE_STYLES: Record<RagProvenance, { label: string; cls: string }> = {
  uploaded_source: {
    label: 'Uploaded Course Notes',
    cls: 'bg-teal-50 text-teal-800 border-teal-200',
  },
  web_fallback: {
    label: 'Web Fallback (Tavily)',
    cls: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  },
  hybrid_notes_and_web: {
    label: 'Notes + Web Fallback',
    cls: 'bg-sky-50 text-sky-800 border-sky-200',
  },
  ai_explanation: {
    label: 'No Source Match (Disclosure)',
    cls: 'bg-amber-50 text-amber-800 border-amber-200',
  },
};

export const StudyCopilotView: React.FC = () => {
  const {
    subjects,
    topics,
    learnerStates,
    selectedSubjectId,
    setSelectedSubjectId,
    backendMode,
  } = useCognition();

  const [focusedTopicId, setFocusedTopicId] = useState<string>('');
  const [allowWebFallback, setAllowWebFallback] = useState<boolean>(true);
  const [question, setQuestion] = useState<string>('');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isAsking, setIsAsking] = useState<boolean>(false);
  const [isReindexing, setIsReindexing] = useState<boolean>(false);
  const [ragStatus, setRagStatus] = useState<RagStatusResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const activeSubject = useMemo(
    () => subjects.find((s) => s.id === selectedSubjectId) ?? subjects[0] ?? null,
    [subjects, selectedSubjectId]
  );

  const subjectTopics = useMemo(
    () => (activeSubject ? topics.filter((t) => t.subjectId === activeSubject.id) : []),
    [topics, activeSubject]
  );

  const selectedTopic = useMemo(
    () => subjectTopics.find((t) => t.id === focusedTopicId) ?? null,
    [subjectTopics, focusedTopicId]
  );

  const selectedMastery = useMemo(() => {
    if (!selectedTopic) return null;
    return learnerStates.find((ls) => ls.topicId === selectedTopic.id) ?? null;
  }, [learnerStates, selectedTopic]);

  useEffect(() => {
    setFocusedTopicId('');
  }, [activeSubject?.id]);

  useEffect(() => {
    if (backendMode !== 'live' || !activeSubject) {
      setRagStatus(null);
      return;
    }
    let cancelled = false;
    void apiFetchRagStatus(activeSubject.id)
      .then((res) => {
        if (!cancelled) setRagStatus(res);
      })
      .catch(() => {
        if (!cancelled) setRagStatus(null);
      });
    return () => {
      cancelled = true;
    };
  }, [backendMode, activeSubject?.id]);

  const suggestedPrompts = useMemo(() => {
    if (!activeSubject) return [];
    const firstTopic = selectedTopic ?? subjectTopics[0];
    const topicLabel = firstTopic?.name ?? activeSubject.name;
    return [
      `Summarize the key exam rules for ${topicLabel} from my notes.`,
      `What common mistakes or conditions appear in ${topicLabel}?`,
      `Explain a real-world engineering example beyond my uploaded ${activeSubject.name} slides.`,
    ];
  }, [activeSubject, selectedTopic, subjectTopics]);

  const handleReindex = async () => {
    if (!activeSubject || backendMode !== 'live') return;
    setIsReindexing(true);
    setErrorMsg(null);
    try {
      const res = await apiReindexRag(activeSubject.id);
      const updated = await apiFetchRagStatus(activeSubject.id);
      setRagStatus({
        ...updated,
        indexed_chunk_count: res.subject_chunk_count,
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to reindex Chroma vectors');
    } finally {
      setIsReindexing(false);
    }
  };

  const handleSend = async (promptText?: string) => {
    const trimmed = (promptText ?? question).trim();
    if (!trimmed || !activeSubject || isAsking) return;

    setErrorMsg(null);
    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: trimmed,
    };
    const nextMessages = [...messages, userMsg];
    setMessages(nextMessages);
    if (!promptText) setQuestion('');

    if (backendMode !== 'live') {
      setMessages([
        ...nextMessages,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content:
            'Study Copilot uses LangGraph + Chroma + Tavily on the FastAPI backend. Start the backend (`uvicorn app.main:app --reload`) and click "FastAPI Live" in the header to query your indexed PDFs and web fallback.',
          provenance: 'ai_explanation',
          traceSteps: ['offline_mode -> fast_api_required'],
        },
      ]);
      return;
    }

    setIsAsking(true);
    try {
      const historyPayload = messages.slice(-6).map((m) => ({
        role: m.role,
        content: m.content,
      }));
      const res = await apiAskRag({
        subjectId: activeSubject.id,
        question: trimmed,
        topicId: selectedTopic?.id ?? null,
        allowWebFallback,
        chatHistory: historyPayload,
      });

      setMessages([
        ...nextMessages,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: res.answer,
          provenance: res.provenance,
          citations: res.citations,
          traceSteps: res.trace_steps,
          llmProvider: res.llm_provider,
          usedWebFallback: res.used_web_fallback,
        },
      ]);
      setRagStatus((prev) =>
        prev ? { ...prev, indexed_chunk_count: res.indexed_chunk_count } : prev
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Study Copilot request failed');
    } finally {
      setIsAsking(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Header & Controls Card */}
      <section className="bg-white rounded-2xl border border-[#E6E3DA] p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center justify-center w-8 h-8 rounded-xl bg-indigo-50 border border-indigo-200 text-[#3D5AFE]">
                <Bot className="w-4 h-4" />
              </span>
              <div>
                <h1 className="text-lg font-semibold tracking-tight text-[#171B26]">
                  Course Second Brain & Study Copilot
                </h1>
                <p className="text-xs text-[#5A6272]">
                  LangGraph Agentic RAG: searches your Chroma course notes first, grades relevance, and falls back to Tavily web search only when notes fall short.
                </p>
              </div>
            </div>
          </div>

          {/* Live Stack Status Pills */}
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono-data">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#FAF9F5] border border-[#E6E3DA] text-[#374151]">
              <Database className="w-3 h-3 text-teal-600" />
              Chroma: {ragStatus ? `${ragStatus.indexed_chunk_count} chunks` : 'Offline'}
            </span>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#FAF9F5] border border-[#E6E3DA] text-[#374151]">
              <Sparkles className="w-3 h-3 text-[#3D5AFE]" />
              LLM: {ragStatus ? ragStatus.llm_provider : 'N/A'}
            </span>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#FAF9F5] border border-[#E6E3DA] text-[#374151]">
              <Globe className="w-3 h-3 text-indigo-600" />
              Tavily: {ragStatus?.tavily_configured ? 'Ready' : 'Key unset'}
            </span>
          </div>
        </div>

        {/* Selectors Row */}
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 pt-2 border-t border-[#EFECE5]">
          <div className="md:col-span-4">
            <label className="block text-[11px] font-medium text-[#5A6272] mb-1">
              Subject Scope (Isolated in Chroma)
            </label>
            <select
              value={activeSubject?.id ?? ''}
              onChange={(e) => setSelectedSubjectId(e.target.value)}
              className="w-full rounded-lg border border-[#E6E3DA] bg-[#FAF9F5] px-3 py-2 text-xs text-[#171B26]"
            >
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} · {s.name}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-4">
            <label className="block text-[11px] font-medium text-[#5A6272] mb-1">
              Topic Focus (Adapts Explanation to BKT Mastery)
            </label>
            <select
              value={focusedTopicId}
              onChange={(e) => setFocusedTopicId(e.target.value)}
              className="w-full rounded-lg border border-[#E6E3DA] bg-[#FAF9F5] px-3 py-2 text-xs text-[#171B26]"
            >
              <option value="">All Topics in Subject</option>
              {subjectTopics.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.unitName}: {t.name}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-4 flex items-end justify-between gap-2">
            <label className="inline-flex items-center gap-2 text-xs text-[#374151] cursor-pointer py-2">
              <input
                type="checkbox"
                checked={allowWebFallback}
                onChange={(e) => setAllowWebFallback(e.target.checked)}
                className="rounded border-[#C9C4B6] text-[#3D5AFE]"
              />
              <span>Allow Tavily web fallback</span>
            </label>

            <button
              type="button"
              onClick={() => void handleReindex()}
              disabled={backendMode !== 'live' || isReindexing || !activeSubject}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-[#E6E3DA] bg-[#FAF9F5] hover:bg-[#ECE9E0] text-xs font-medium text-[#171B26] disabled:opacity-50 cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isReindexing ? 'animate-spin' : ''}`} />
              Re-index Notes
            </button>
          </div>
        </div>

        {selectedMastery && (
          <div className="flex flex-wrap items-center gap-2 text-xs bg-[#FAF9F5] border border-[#E6E3DA] rounded-xl px-3 py-2">
            <BookOpen className="w-3.5 h-3.5 text-[#3D5AFE]" />
            <span className="text-[#374151]">
              Cognitive context active for <strong>{selectedTopic?.name}</strong>:
            </span>
            <span className="font-mono-data px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200">
              Mastery {Math.round(selectedMastery.proficiency * 100)}%
            </span>
            <span className="font-mono-data px-2 py-0.5 rounded bg-teal-50 text-teal-800 border border-teal-200">
              Retention {Math.round(selectedMastery.retention * 100)}%
            </span>
          </div>
        )}
      </section>

      {/* Chat & Trace Workspace */}
      <section className="bg-white rounded-2xl border border-[#E6E3DA] flex flex-col overflow-hidden shadow-xs">
        <div className="p-5 space-y-4 min-h-[360px] max-h-[540px] overflow-y-auto">
          {messages.length === 0 ? (
            <div className="py-8 text-center space-y-4">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#FAF9F5] border border-[#E6E3DA] text-xs text-[#5A6272]">
                <Workflow className="w-3.5 h-3.5 text-[#3D5AFE]" />
                Hybrid Chroma Retrieval → Relevance Grader → Tavily Fallback → Cited Answer
              </div>
              <p className="text-sm text-[#5A6272] max-w-xl mx-auto">
                Ask anything about <strong>{activeSubject?.name ?? 'your course'}</strong>. Answers from your uploaded PDFs/notes show exact page citations; gaps trigger Tavily web search with explicit provenance.
              </p>
              <div className="flex flex-wrap justify-center gap-2 pt-2">
                {suggestedPrompts.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void handleSend(prompt)}
                    className="text-left text-xs px-3 py-2 rounded-xl border border-[#E6E3DA] bg-[#FAF9F5] hover:bg-[#ECE9E0] text-[#171B26] transition-colors cursor-pointer max-w-xs"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col ${msg.role === 'user' ? 'items-end' : 'items-start'}`}
              >
                <div
                  className={`max-w-3xl rounded-2xl px-4 py-3 text-sm space-y-2.5 ${
                    msg.role === 'user'
                      ? 'bg-[#171B26] text-white'
                      : 'bg-[#FAF9F5] border border-[#E6E3DA] text-[#171B26]'
                  }`}
                >
                  {msg.role === 'assistant' && msg.provenance && (
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 text-[11px] font-medium rounded border ${
                          PROVENANCE_STYLES[msg.provenance].cls
                        }`}
                      >
                        {PROVENANCE_STYLES[msg.provenance].label}
                      </span>
                      {msg.llmProvider && (
                        <span className="text-[10px] font-mono-data text-[#5A6272]">
                          {msg.llmProvider}
                        </span>
                      )}
                    </div>
                  )}

                  <div className="whitespace-pre-wrap leading-relaxed text-[13px]">
                    {msg.content}
                  </div>

                  {msg.traceSteps && msg.traceSteps.length > 0 && (
                    <div className="pt-2 border-t border-[#EFECE5] flex flex-wrap items-center gap-1.5">
                      <span className="text-[10px] font-mono-data uppercase tracking-wider text-[#5A6272] mr-1">
                        LangGraph:
                      </span>
                      {msg.traceSteps.map((step, i) => (
                        <span
                          key={`${msg.id}-step-${i}`}
                          className="text-[10px] font-mono-data px-2 py-0.5 rounded bg-white border border-[#E6E3DA] text-[#374151]"
                        >
                          {step}
                        </span>
                      ))}
                    </div>
                  )}

                  {msg.citations && msg.citations.length > 0 && (
                    <div className="pt-2 border-t border-[#EFECE5] space-y-1.5">
                      <div className="text-[10px] font-mono-data uppercase tracking-wider text-[#5A6272]">
                        Citations ({msg.citations.length})
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {msg.citations.map((cit, idx) => (
                          <div
                            key={`${msg.id}-cit-${idx}`}
                            className="p-2 rounded-lg bg-white border border-[#E6E3DA] text-[11px] space-y-1"
                          >
                            <div className="flex items-center justify-between gap-2 font-medium text-[#171B26]">
                              <span className="truncate">{cit.label}</span>
                              {cit.url ? (
                                <a
                                  href={cit.url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-0.5 text-[#3D5AFE] hover:underline shrink-0"
                                >
                                  Web <ExternalLink className="w-3 h-3" />
                                </a>
                              ) : cit.score !== null && cit.score !== undefined ? (
                                <span className="font-mono-data text-[10px] text-teal-700 shrink-0">
                                  {Math.round(cit.score * 100)}% match
                                </span>
                              ) : null}
                            </div>
                            <p className="text-[#5A6272] line-clamp-2">{cit.snippet}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
        </div>

        {errorMsg && (
          <div className="mx-5 mb-3 p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">
            {errorMsg}
          </div>
        )}

        {/* Composer */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void handleSend();
          }}
          className="p-4 border-t border-[#E6E3DA] bg-[#FAF9F5] flex items-center gap-2"
        >
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={`Ask about ${activeSubject?.name ?? 'your course'} notes...`}
            className="flex-1 rounded-xl border border-[#E6E3DA] bg-white px-3.5 py-2.5 text-sm text-[#171B26] focus:outline-none focus:ring-2 focus:ring-[#3D5AFE]/30"
          />
          <button
            type="submit"
            disabled={!question.trim() || isAsking || !activeSubject}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-[#171B26] hover:bg-[#2A3142] text-white text-xs font-medium disabled:opacity-50 cursor-pointer transition-colors"
          >
            <Send className="w-3.5 h-3.5" />
            {isAsking ? 'Thinking…' : 'Ask'}
          </button>
        </form>
      </section>
    </div>
  );
};
