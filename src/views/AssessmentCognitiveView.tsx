import React, { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Brain,
  CheckCircle2,
  Clock,
  Compass,
  Eye,
  HelpCircle,
  Sparkles,
  XCircle,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { summarizeCognitiveInsights } from '../engines/cognitive';
import { useCognition } from '../state/CognitionContext';

function formatElapsed(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

export const AssessmentCognitiveView: React.FC = () => {
  const {
    subjects,
    topics,
    questions,
    learnerStates,
    responseHistory,
    priorities,
    focusedTopicId,
    setFocusedTopicId,
    submitAssessmentAnswer,
    setActiveTab,
  } = useCognition();

  const [formatFilter, setFormatFilter] = useState<'all' | 'mcq' | 'written'>('all');
  const [selectedTopicFilter, setSelectedTopicFilter] = useState<string>(
    focusedTopicId ?? 'all'
  );
  const [questionIndex, setQuestionIndex] = useState(0);
  const [selectedOption, setSelectedOption] = useState<number | null>(null);
  const [writtenAnswer, setWrittenAnswer] = useState('');
  const [revealedSolution, setRevealedSolution] = useState(false);
  const [confidence, setConfidence] = useState<number>(75);
  const [showHint, setShowHint] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [submittedResult, setSubmittedResult] = useState<{
    isCorrect: boolean;
    explanation: string;
    citation: string;
    recordedSeconds: number;
  } | null>(null);

  const formatFilteredQuestions = useMemo(() => {
    if (formatFilter === 'mcq') {
      return questions.filter((q) => Boolean(q.options && q.correctOptionIndex !== undefined));
    }
    if (formatFilter === 'written') {
      return questions.filter((q) => !(q.options && q.correctOptionIndex !== undefined));
    }
    return questions;
  }, [questions, formatFilter]);

  const filteredQuestions = useMemo(() => {
    const activeFilter =
      focusedTopicId && selectedTopicFilter === focusedTopicId
        ? focusedTopicId
        : selectedTopicFilter;
    if (activeFilter === 'all') return formatFilteredQuestions;
    const matches = formatFilteredQuestions.filter((q) =>
      q.topicMappings.some((m) => m.topicId === activeFilter)
    );
    return matches.length > 0 ? matches : formatFilteredQuestions;
  }, [formatFilteredQuestions, selectedTopicFilter, focusedTopicId]);

  const currentQ =
    filteredQuestions.length > 0
      ? filteredQuestions[questionIndex % filteredQuestions.length]
      : undefined;

  const isMcq = Boolean(currentQ?.options && currentQ.correctOptionIndex !== undefined);

  // Live response timer: pauses once submitted or self-grade solution is revealed
  useEffect(() => {
    if (!currentQ || submittedResult || revealedSolution) return;
    const timer = window.setInterval(() => {
      setElapsedSeconds((s) => s + 1);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [currentQ?.id, submittedResult, revealedSolution]);

  const topicMap = new Map(topics.map((t) => [t.id, t]));
  const subjectMap = new Map(subjects.map((s) => [s.id, s]));
  const stateMap = new Map(learnerStates.map((s) => [s.topicId, s]));
  const priorityMap = new Map(priorities.map((p) => [p.topicId, p]));

  const insights = useMemo(
    () => summarizeCognitiveInsights(learnerStates, responseHistory),
    [learnerStates, responseHistory]
  );

  const cognitiveChartData = topics.slice(0, 8).map((t) => {
    const st = stateMap.get(t.id);
    return {
      name: t.name.length > 14 ? t.name.slice(0, 13) + '…' : t.name,
      proficiency: Math.round((st?.proficiency ?? 0) * 100),
      retention: Math.round((st?.retention ?? 0) * 100),
    };
  });

  const primaryTopicId = currentQ?.topicMappings[0]?.topicId ?? '';
  const primaryTopic = topicMap.get(primaryTopicId);
  const primaryTopicState = stateMap.get(primaryTopicId);
  const primaryTopicPriority = priorityMap.get(primaryTopicId);

  const getFallbackSolution = (): { explanation: string; citation: string } => {
    if (currentQ?.solutionExplanation) {
      return {
        explanation: currentQ.solutionExplanation,
        citation: currentQ.sourceCitation ?? 'Syllabus assessment bank',
      };
    }
    const firstNote = primaryTopic?.summaryNotes?.[0];
    if (firstNote) {
      return {
        explanation: firstNote.text,
        citation: firstNote.citation,
      };
    }
    return {
      explanation: `Review key steps for ${primaryTopic?.name ?? 'this topic'} against your lecture notes.`,
      citation: 'Syllabus assessment bank',
    };
  };

  const submitOutcome = (isCorrect: boolean) => {
    if (!currentQ) return;
    const topicId = currentQ.topicMappings[0]?.topicId ?? topics[0]?.id ?? '';
    if (!topicId) return;
    const recordedSeconds = Math.max(1, elapsedSeconds);

    submitAssessmentAnswer({
      questionId: currentQ.id,
      topicId,
      cognitiveType: currentQ.cognitiveType,
      isCorrect,
      confidencePercent: confidence,
      hintsUsed: showHint ? 1 : 0,
      responseTimeSeconds: recordedSeconds,
    });

    const ref = getFallbackSolution();
    setSubmittedResult({
      isCorrect,
      explanation: ref.explanation,
      citation: ref.citation,
      recordedSeconds,
    });
  };

  const handleMcqSubmit = () => {
    if (!currentQ || selectedOption === null) return;
    submitOutcome(selectedOption === currentQ.correctOptionIndex);
  };

  const resetQuestionUi = () => {
    setSelectedOption(null);
    setWrittenAnswer('');
    setRevealedSolution(false);
    setShowHint(false);
    setSubmittedResult(null);
    setElapsedSeconds(0);
    setConfidence(75);
  };

  const handleNextQuestion = () => {
    setQuestionIndex((i) => i + 1);
    resetQuestionUi();
  };

  const refSolution = getFallbackSolution();

  return (
    <div className="space-y-6">
      {/* Cognitive Insight Banner (PRD Section 3.4) */}
      <div className="bg-white rounded-xl border border-[#E6E3DA] p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1.5">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#3D5AFE]">
            <Brain className="w-4 h-4" />
            Cognitive Intelligence Evidence Summary
          </div>
          <p className="text-sm font-medium text-[#171B26]">{insights.headlineInsight}</p>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          <div className="px-3.5 py-2 rounded-lg bg-[#FAF9F5] border border-[#E6E3DA] text-center">
            <div className="text-[10px] uppercase text-[#5A6272]">Calibration</div>
            <div className="font-mono-data text-sm font-semibold text-amber-700">
              {insights.calibrationLabel} ({insights.meanCalibrationBias > 0 ? '+' : ''}
              {Math.round(insights.meanCalibrationBias * 100)}%)
            </div>
          </div>
          <button
            onClick={() => setActiveTab('planner')}
            className="px-3.5 py-2.5 rounded-lg bg-[#F6F5F1] hover:bg-[#ECE9E0] border border-[#E6E3DA] text-xs font-medium text-[#171B26] cursor-pointer"
          >
            View Replanned Timetable
          </button>
        </div>
      </div>

      {/* Main Split: Interactive Quiz Runner + Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Assessment Lab */}
        <section className="lg:col-span-6 bg-white rounded-xl border border-[#E6E3DA] p-5 space-y-4">
          <div className="flex flex-col gap-3 border-b border-[#EFECE5] pb-3">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-[#171B26] flex items-center gap-2">
                  <Compass className="w-4 h-4 text-[#3D5AFE]" />
                  Assessment Lab
                </h2>
                <p className="text-xs text-[#5A6272]">
                  Supports timed MCQs &amp; self-graded derivations / numericals.
                </p>
              </div>
              {currentQ && (
                <span
                  aria-label="Question timer"
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#FAF9F5] border border-[#E6E3DA] font-mono-data text-xs font-semibold text-[#171B26]"
                >
                  <Clock className="w-3.5 h-3.5 text-[#3D5AFE]" />
                  {formatElapsed(elapsedSeconds)}
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Filter quiz by format"
                value={formatFilter}
                onChange={(e) => {
                  setFormatFilter(e.target.value as 'all' | 'mcq' | 'written');
                  setQuestionIndex(0);
                  resetQuestionUi();
                }}
                className="text-xs border border-[#E6E3DA] rounded-lg px-2.5 py-1.5 bg-[#FAF9F5]"
              >
                <option value="all">All Formats ({questions.length})</option>
                <option value="mcq">
                  MCQ Only ({questions.filter((q) => Boolean(q.options && q.correctOptionIndex !== undefined)).length})
                </option>
                <option value="written">
                  Written / Numerical Self-Grade (
                  {questions.filter((q) => !(q.options && q.correctOptionIndex !== undefined)).length})
                </option>
              </select>

              <select
                aria-label="Filter quiz by topic"
                value={selectedTopicFilter}
                onChange={(e) => {
                  setSelectedTopicFilter(e.target.value);
                  setFocusedTopicId(e.target.value === 'all' ? null : e.target.value);
                  setQuestionIndex(0);
                  resetQuestionUi();
                }}
                className="text-xs border border-[#E6E3DA] rounded-lg px-2.5 py-1.5 bg-[#FAF9F5] flex-1 min-w-[160px]"
              >
                <option value="all">All Topics ({formatFilteredQuestions.length})</option>
                {topics
                  .filter((t) =>
                    formatFilteredQuestions.some((q) =>
                      q.topicMappings.some((m) => m.topicId === t.id)
                    )
                  )
                  .map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
              </select>
            </div>
          </div>

          {!currentQ && (
            <div className="p-6 rounded-xl bg-[#FAF9F5] border border-[#E6E3DA] text-center text-xs text-[#5A6272]">
              No questions match this filter yet. Switch format filter or upload a PYQ.
            </div>
          )}

          {currentQ && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono-data font-semibold text-[#3D5AFE]">
                    {subjectMap.get(currentQ.subjectId)?.code}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-[#F6F5F1] border border-[#E6E3DA]">
                    {primaryTopic?.name}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 capitalize">
                    {currentQ.cognitiveType}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                    {currentQ.questionFormat}
                  </span>
                </div>
                <span className="font-mono-data text-[#5A6272]">
                  {currentQ.marks} marks · Diff {currentQ.difficulty}/5
                </span>
              </div>

              <p className="text-sm font-medium text-[#171B26] leading-relaxed">
                {currentQ.questionText}
              </p>

              {/* Mode A: MCQ Options */}
              {isMcq ? (
                <div className="space-y-2">
                  {currentQ.options?.map((opt, idx) => {
                    const isChosen = selectedOption === idx;
                    const isCorrectOption = idx === currentQ.correctOptionIndex;
                    let cls =
                      'border-[#E6E3DA] bg-[#FAF9F5] hover:border-[#C9C4B6] text-[#171B26]';
                    if (submittedResult) {
                      if (isCorrectOption) cls = 'border-teal-500 bg-teal-50 text-teal-950';
                      else if (isChosen) cls = 'border-rose-400 bg-rose-50 text-rose-950';
                    } else if (isChosen) {
                      cls = 'border-[#3D5AFE] bg-indigo-50/70 text-[#171B26]';
                    }

                    return (
                      <button
                        key={idx}
                        disabled={Boolean(submittedResult)}
                        onClick={() => setSelectedOption(idx)}
                        className={`w-full text-left px-3.5 py-2.5 rounded-lg border text-xs sm:text-sm transition-colors cursor-pointer disabled:cursor-default ${cls}`}
                      >
                        <span className="font-mono-data font-semibold mr-2">
                          {String.fromCharCode(65 + idx)}.
                        </span>
                        {opt}
                      </button>
                    );
                  })}
                </div>
              ) : (
                /* Mode B: Non-MCQ Scratchpad + Self-Grade Rubric */
                <div className="space-y-3">
                  <textarea
                    rows={4}
                    disabled={Boolean(submittedResult)}
                    value={writtenAnswer}
                    onChange={(e) => setWrittenAnswer(e.target.value)}
                    placeholder="Work through your derivation, formula, or final numerical value here before revealing the reference solution…"
                    className="w-full px-3.5 py-2.5 rounded-lg border border-[#E6E3DA] bg-[#FAF9F5] text-xs sm:text-sm focus:outline-none focus:border-[#3D5AFE]"
                  />

                  {revealedSolution && !submittedResult && (
                    <div className="p-3.5 rounded-xl bg-indigo-50/70 border border-indigo-200 space-y-2.5">
                      <div className="flex items-center justify-between text-xs font-semibold text-indigo-950">
                        <span>Reference Solution &amp; Grading Rubric</span>
                        <span className="font-mono-data text-[#5A6272]">
                          Time: {formatElapsed(elapsedSeconds)}
                        </span>
                      </div>
                      <p className="text-xs text-[#171B26] leading-relaxed">
                        {refSolution.explanation}
                      </p>
                      <div className="text-[11px] font-mono-data text-[#5A6272]">
                        Source: {refSolution.citation}
                      </div>
                      <div className="grid grid-cols-2 gap-2 pt-1">
                        <button
                          onClick={() => submitOutcome(true)}
                          className="py-2 px-3 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          Got It Right
                        </button>
                        <button
                          onClick={() => submitOutcome(false)}
                          className="py-2 px-3 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer"
                        >
                          <XCircle className="w-3.5 h-3.5" />
                          Missed / Needs Practice
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Hint + Confidence Calibration Slider */}
              {!submittedResult && !( !isMcq && revealedSolution ) && (
                <div className="space-y-3 pt-2 border-t border-[#EFECE5]">
                  <div className="flex items-center justify-between">
                    <button
                      type="button"
                      onClick={() => setShowHint((h) => !h)}
                      className="inline-flex items-center gap-1.5 text-xs text-[#3D5AFE] hover:underline cursor-pointer"
                    >
                      <HelpCircle className="w-3.5 h-3.5" />
                      {showHint ? 'Hide Hint' : 'Use Hint (-15% effective mastery credit)'}
                    </button>
                  </div>

                  {showHint && (
                    <div className="p-2.5 rounded-lg bg-indigo-50 border border-indigo-200 text-xs text-indigo-950">
                      <strong>Hint:</strong>{' '}
                      {currentQ.hint ?? `Check key definitions & formulas under ${primaryTopic?.name ?? 'this topic'}.`}
                    </div>
                  )}

                  <div>
                    <div className="flex justify-between text-xs mb-1">
                      <span className="text-[#5A6272] font-medium">
                        How confident are you in this answer?
                      </span>
                      <span className="font-mono-data font-semibold text-[#171B26]">
                        {confidence}%
                      </span>
                    </div>
                    <input
                      type="range"
                      min={10}
                      max={100}
                      step={5}
                      value={confidence}
                      onChange={(e) => setConfidence(Number(e.target.value))}
                      className="w-full accent-[#3D5AFE]"
                    />
                  </div>

                  {isMcq ? (
                    <button
                      disabled={selectedOption === null}
                      onClick={handleMcqSubmit}
                      className="w-full py-2.5 rounded-lg bg-[#3D5AFE] hover:bg-[#3048D9] disabled:opacity-45 text-white text-sm font-medium cursor-pointer disabled:cursor-not-allowed"
                    >
                      Submit Answer &amp; Update Cognitive Profile
                    </button>
                  ) : (
                    <button
                      onClick={() => setRevealedSolution(true)}
                      className="w-full py-2.5 rounded-lg bg-[#171B26] hover:bg-[#2A3142] text-white text-sm font-medium inline-flex items-center justify-center gap-2 cursor-pointer"
                    >
                      <Eye className="w-4 h-4" />
                      Reveal Reference Solution &amp; Self-Grade
                    </button>
                  )}
                </div>
              )}

              {/* Post-Submission Adaptive Feedback */}
              {submittedResult && (
                <div
                  className={`p-4 rounded-xl border space-y-2 ${
                    submittedResult.isCorrect
                      ? 'bg-teal-50/70 border-teal-200'
                      : 'bg-rose-50/70 border-rose-200'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-sm font-semibold">
                      {submittedResult.isCorrect ? (
                        <>
                          <CheckCircle2 className="w-4 h-4 text-teal-700" />
                          <span className="text-teal-900">
                            Correct ({submittedResult.recordedSeconds}s)
                          </span>
                        </>
                      ) : (
                        <>
                          <XCircle className="w-4 h-4 text-rose-700" />
                          <span className="text-rose-900">
                            Missed ({confidence}% conf · {submittedResult.recordedSeconds}s)
                          </span>
                        </>
                      )}
                    </div>
                    <span className="font-mono-data text-xs text-[#5A6272]">
                      New Kᵢ: {Math.round((primaryTopicState?.proficiency ?? 0) * 100)}% · Qᵢ:{' '}
                      {primaryTopicPriority?.Q.toFixed(2)}
                    </span>
                  </div>

                  <p className="text-xs text-[#171B26] leading-relaxed">
                    {submittedResult.explanation}
                  </p>
                  <div className="text-[11px] font-mono-data text-[#5A6272]">
                    Source: {submittedResult.citation}
                  </div>

                  <button
                    onClick={handleNextQuestion}
                    className="mt-2 inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#171B26] text-white text-xs font-medium cursor-pointer"
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                    Next Question
                  </button>
                </div>
              )}
            </div>
          )}
        </section>

        {/* Right: Cognitive Profile Charts & Recent Log */}
        <section className="lg:col-span-6 space-y-5">
          <div className="bg-white rounded-xl border border-[#E6E3DA] p-5">
            <h3 className="text-sm font-semibold text-[#171B26] mb-1 flex items-center gap-2">
              <Activity className="w-4 h-4 text-[#0D9488]" />
              Estimated Proficiency (Kᵢ) vs. Retention (%)
            </h3>
            <p className="text-xs text-[#5A6272] mb-4">
              Statistical EWMA proficiency paired with exponential retention estimates
            </p>
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={cognitiveChartData} margin={{ left: -12, right: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" />
                  <XAxis dataKey="name" tick={{ fontSize: 10, fill: 'var(--text-secondary)' }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: 'var(--text-secondary)' }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="proficiency" name="Proficiency Kᵢ (%)" fill="#3D5AFE" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="retention" name="Retention (%)" fill="#0D9488" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="bg-white rounded-xl border border-[#E6E3DA] p-5">
            <h3 className="text-sm font-semibold text-[#171B26] mb-3">
              Recent Assessment Interaction Log
            </h3>
            <div className="divide-y divide-[#EFECE5] max-h-56 overflow-y-auto">
              {responseHistory.slice(0, 8).map((r) => (
                <div key={r.id} className="py-2 flex items-center justify-between text-xs gap-2">
                  <div className="min-w-0">
                    <span className="font-medium text-[#171B26]">
                      {topicMap.get(r.topicId)?.name ?? r.topicId}
                    </span>
                    <span className="text-[#5A6272] ml-2 capitalize">({r.cognitiveType})</span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0 font-mono-data">
                    <span className="text-[#5A6272]">{r.responseTimeSeconds}s</span>
                    <span className="text-[#5A6272]">{r.confidencePercent}% conf</span>
                    <span
                      className={`px-1.5 py-0.5 rounded ${
                        r.isCorrect
                          ? 'bg-teal-50 text-teal-800'
                          : 'bg-rose-50 text-rose-800'
                      }`}
                    >
                      {r.isCorrect ? 'Correct' : 'Missed'}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>
    </div>
  );
};
