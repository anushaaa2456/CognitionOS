import React from 'react';
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CalendarClock,
  CheckCircle2,
  Clock,
  FileText,
  Sparkles,
  Target,
} from 'lucide-react';
import { ActivityBadge, CoverageBadge, EvidenceBadge } from '../components/Badges';
import { useCognition } from '../state/CognitionContext';

export const TodayView: React.FC = () => {
  const {
    subjects,
    exams,
    topics,
    documents,
    learnerStates,
    priorities,
    studyPlan,
    completeSession,
    markSessionMissed,
    launchTopicPractice,
    setActiveTab,
    setSelectedSubjectId,
    seedDemoWorkspace,
    currentUser,
  } = useCognition();

  if (subjects.length === 0) {
    return (
      <div className="bg-white rounded-2xl border border-[#E6E3DA] p-8 max-w-2xl mx-auto text-center space-y-4">
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-indigo-50 text-[#3D5AFE] border border-indigo-200 text-xs font-medium">
          <Sparkles className="w-3.5 h-3.5" />
          Welcome{currentUser ? `, ${currentUser.full_name}` : ''}
        </div>
        <h2 className="font-serif-editorial text-2xl font-semibold text-[#171B26]">
          Your academic workspace is empty.
        </h2>
        <p className="text-sm text-[#5A6272] max-w-lg mx-auto leading-relaxed">
          Start from scratch by creating your first subject and syllabus topics, or load the Section 20 three-exam engineering demonstration dataset.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
          <button
            onClick={() => setActiveTab('subjects')}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#3D5AFE] hover:bg-[#3048D9] text-white text-sm font-medium cursor-pointer"
          >
            <BookOpen className="w-4 h-4" />
            Create First Subject & Syllabus
          </button>
          <button
            onClick={() => void seedDemoWorkspace()}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#F6F5F1] hover:bg-[#ECE9E0] border border-[#E6E3DA] text-[#171B26] text-sm font-medium cursor-pointer"
          >
            <Sparkles className="w-4 h-4 text-[#3D5AFE]" />
            Load Section 20 Demo Semester
          </button>
        </div>
      </div>
    );
  }

  const subjectMap = new Map(subjects.map((s) => [s.id, s]));
  const topicMap = new Map(topics.map((t) => [t.id, t]));
  const stateMap = new Map(learnerStates.map((s) => [s.topicId, s]));

  const topPriority = priorities[0];
  const topTopic = topPriority ? topicMap.get(topPriority.topicId) : undefined;
  const topSubject = topTopic ? subjectMap.get(topTopic.subjectId) : undefined;
  const topState = topTopic ? stateMap.get(topTopic.id) : undefined;

  const findDocRef = (topicId: string): string => {
    for (const d of documents) {
      const m = d.topicMappings.find((x) => x.topicId === topicId);
      if (m) return `${d.fileName} (${m.pageReference})`;
    }
    return 'No uploaded PDF yet — review syllabus guide & baseline notes';
  };

  const todaySessions = studyPlan.sessions.filter((s) => s.dayOffset === 0);
  const completedCount = studyPlan.sessions.filter((s) => s.status === 'completed').length;
  const missedCount = studyPlan.sessions.filter((s) => s.status === 'missed').length;
  const adherencePct =
    completedCount + missedCount === 0
      ? 100
      : Math.round((completedCount / (completedCount + missedCount)) * 100);

  const pendingVerificationCount =
    documents.reduce(
      (acc, d) => acc + d.topicMappings.filter((m) => !m.userVerified && m.confidence < 0.78).length,
      0
    );

  return (
    <div className="space-y-6">
      {/* 1. Approaching Examinations Strip */}
      <section aria-label="Upcoming examinations">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[#5A6272]">
            1 · Approaching Examinations
          </h2>
          <button
            onClick={() => setActiveTab('planner')}
            className="text-xs font-medium text-[#3D5AFE] hover:underline flex items-center gap-1"
          >
            Open Exam Planner <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {exams.map((exam) => {
            const subj = subjectMap.get(exam.subjectId);
            const scopedTopics = topics.filter((t) => exam.scopedTopicIds.includes(t.id));
            const avgProf =
              scopedTopics.length > 0
                ? Math.round(
                    (scopedTopics.reduce((sum, t) => sum + (stateMap.get(t.id)?.proficiency ?? 0), 0) /
                      scopedTopics.length) *
                      100
                  )
                : 0;
            const urgencyColor =
              exam.daysUntil <= 7
                ? 'text-rose-700 bg-rose-50 border-rose-200'
                : exam.daysUntil <= 11
                ? 'text-amber-800 bg-amber-50 border-amber-200'
                : 'text-teal-800 bg-teal-50 border-teal-200';

            return (
              <div
                key={exam.id}
                onClick={() => {
                  if (subj) {
                    setSelectedSubjectId(subj.id);
                    setActiveTab('subjects');
                  }
                }}
                className="cursor-pointer bg-white rounded-xl border border-[#E6E3DA] p-4 hover:border-[#C9C4B6] transition-colors"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="text-[11px] font-mono-data font-medium text-[#5A6272]">
                      {subj?.code} · {exam.examType}
                    </span>
                    <h3 className="text-sm font-semibold text-[#171B26] mt-0.5">{exam.name}</h3>
                  </div>
                  <span className={`px-2 py-0.5 text-xs font-mono-data font-semibold rounded-md border whitespace-nowrap shrink-0 ${urgencyColor}`}>
                    {exam.daysUntil}d left
                  </span>
                </div>
                <div className="mt-3">
                  <div className="flex justify-between text-xs text-[#5A6272] mb-1">
                    <span>Estimated readiness ({scopedTopics.length} topics)</span>
                    <span className="font-mono-data font-medium text-[#171B26]">{avgProf}%</span>
                  </div>
                  <div className="h-1.5 w-full bg-[#EFECE5] rounded-full overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all"
                      style={{
                        width: `${avgProf}%`,
                        backgroundColor: subj?.color ?? '#3D5AFE',
                      }}
                    />
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* 2. Hero Recommendation: What Should I Study Next? */}
      {topPriority && topTopic && topSubject && (
        <section aria-label="Recommended next activity">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-[#5A6272]">
              2 · Recommended Next Study Activity
            </h2>
            <span className="text-xs text-[#5A6272] font-mono-data">
              Plan v{studyPlan.version} · Updated {studyPlan.generatedAt}
            </span>
          </div>

          <div className="bg-white rounded-2xl border border-[#E6E3DA] p-6 shadow-xs">
            <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-6">
              <div className="space-y-3 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-xs font-semibold text-white"
                    style={{ backgroundColor: topSubject.color }}
                  >
                    <Sparkles className="w-3 h-3" /> {topSubject.code}
                  </span>
                  <ActivityBadge type={topPriority.recommendedActivity} />
                  <EvidenceBadge level={topPriority.evidenceLevel} />
                  <CoverageBadge status={topTopic.coverageStatus} />
                </div>

                <h3 className="font-serif-editorial text-2xl sm:text-3xl font-semibold text-[#171B26] leading-tight">
                  Prioritise {topTopic.name} today.
                </h3>

                <p className="text-sm text-[#3A4150] leading-relaxed max-w-3xl">
                  {topPriority.explanation} Start with{' '}
                  <span className="font-medium text-[#171B26] underline decoration-[#D3D0C7] underline-offset-4">
                    {findDocRef(topTopic.id)}
                  </span>
                  , then run a short diagnostic quiz with confidence tracking.
                </p>

                <div className="flex flex-wrap items-center gap-3 pt-2">
                  <button
                    onClick={() => launchTopicPractice(topTopic.id)}
                    className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#3D5AFE] hover:bg-[#3048D9] text-white text-sm font-medium transition-colors cursor-pointer"
                  >
                    <Target className="w-4 h-4" />
                    Launch Practice Quiz ({topTopic.name})
                  </button>
                  <button
                    onClick={() => {
                      setSelectedSubjectId(topTopic.subjectId);
                      setActiveTab('subjects');
                    }}
                    className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#F6F5F1] hover:bg-[#ECE9E0] text-[#171B26] text-sm font-medium border border-[#E6E3DA] transition-colors cursor-pointer"
                  >
                    <BookOpen className="w-4 h-4" />
                    Inspect Notes & PYQ Evidence
                  </button>
                </div>
              </div>

              {/* Transparent Priority Math Card */}
              <div className="lg:w-80 bg-[#FAF9F5] rounded-xl border border-[#E6E3DA] p-4 space-y-3 shrink-0">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-[#5A6272]">
                    Priority Breakdown (Qᵢ)
                  </span>
                  <span className="font-mono-data text-lg font-bold text-[#3D5AFE]">
                    {topPriority.Q.toFixed(2)}
                  </span>
                </div>

                <div className="grid grid-cols-3 gap-2 text-center">
                  <div className="bg-white rounded-lg border border-[#E6E3DA] p-2">
                    <div className="text-[10px] text-[#5A6272] uppercase">PYQ (Pᵢ)</div>
                    <div className="font-mono-data text-sm font-semibold text-[#171B26]">
                      {topPriority.P.toFixed(2)}
                    </div>
                  </div>
                  <div className="bg-white rounded-lg border border-[#E6E3DA] p-2">
                    <div className="text-[10px] text-[#5A6272] uppercase">Gap (Gᵢ)</div>
                    <div className="font-mono-data text-sm font-semibold text-rose-700">
                      {topPriority.G.toFixed(2)}
                    </div>
                  </div>
                  <div className="bg-white rounded-lg border border-[#E6E3DA] p-2">
                    <div className="text-[10px] text-[#5A6272] uppercase">Urgency (Uᵢ)</div>
                    <div className="font-mono-data text-sm font-semibold text-amber-700">
                      {topPriority.U.toFixed(2)}
                    </div>
                  </div>
                </div>

                <div className="text-xs text-[#5A6272] space-y-1 pt-1 border-t border-[#E6E3DA]">
                  <div className="flex justify-between">
                    <span>PYQ Appearances:</span>
                    <span className="font-mono-data text-[#171B26]">
                      {topPriority.papersAppearingIn}/{topPriority.totalPapersInSubject} papers (
                      {topPriority.historicalMarksShare}% marks)
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span>Proficiency / Retention:</span>
                    <span className="font-mono-data text-[#171B26]">
                      {Math.round((topState?.proficiency ?? 0) * 100)}% /{' '}
                      {Math.round((topState?.retention ?? 0) * 100)}%
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* 3 & 4. Priority Topics Queue + Today's Plan Progress */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* 3. Which Topics Need the Most Attention? */}
        <section className="lg:col-span-7 bg-white rounded-xl border border-[#E6E3DA] p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-xs font-semibold uppercase tracking-wider text-[#5A6272]">
                3 · Topics Requiring Attention
              </h2>
              <p className="text-xs text-[#5A6272] mt-0.5">
                Ranked by Qᵢ = Pᵢ × Gᵢ × Uᵢ with syllabus-coverage floor
              </p>
            </div>
            {pendingVerificationCount > 0 && (
              <button
                onClick={() => setActiveTab('subjects')}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-amber-50 border border-amber-200 text-amber-800 text-xs font-medium hover:bg-amber-100 cursor-pointer"
              >
                <AlertTriangle className="w-3.5 h-3.5" />
                {pendingVerificationCount} uncertain mappings
              </button>
            )}
          </div>

          <div className="divide-y divide-[#EFECE5]">
            {priorities.slice(0, 6).map((item, idx) => {
              const t = topicMap.get(item.topicId);
              const s = t ? subjectMap.get(t.subjectId) : undefined;
              const st = t ? stateMap.get(t.id) : undefined;
              if (!t || !s) return null;

              return (
                <div key={t.id} className="py-3 flex items-center justify-between gap-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono-data text-xs text-[#5A6272] w-4">
                        #{idx + 1}
                      </span>
                      <span
                        className="w-2 h-2 rounded-full shrink-0"
                        style={{ backgroundColor: s.color }}
                      />
                      <button
                        onClick={() => launchTopicPractice(t.id)}
                        className="text-sm font-semibold text-[#171B26] hover:text-[#3D5AFE] truncate text-left cursor-pointer"
                      >
                        {t.name}
                      </button>
                      {!item.prerequisitesMet && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200">
                          Prereq gap
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-1 pl-6 text-xs text-[#5A6272]">
                      <span>{s.code}</span>
                      <span>·</span>
                      <span>
                        PYQ {item.papersAppearingIn}/{item.totalPapersInSubject}
                      </span>
                      <span>·</span>
                      <span>
                        Mastery {Math.round((st?.proficiency ?? 0) * 100)}%
                      </span>
                      <span>·</span>
                      <span>Exam {item.D}d</span>
                    </div>
                  </div>

                  <div className="flex items-center gap-3 shrink-0">
                    <div className="text-right">
                      <div className="font-mono-data text-sm font-semibold text-[#171B26]">
                        {item.Q.toFixed(2)}
                      </div>
                      <div className="text-[10px] text-[#5A6272]">Priority Qᵢ</div>
                    </div>
                    <button
                      onClick={() => launchTopicPractice(t.id)}
                      className="px-2.5 py-1.5 rounded-md border border-[#E6E3DA] hover:border-[#3D5AFE] text-xs font-medium text-[#171B26] hover:text-[#3D5AFE] transition-colors cursor-pointer"
                    >
                      Practice
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* 4. Am I Progressing According to Plan? */}
        <section className="lg:col-span-5 bg-white rounded-xl border border-[#E6E3DA] p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-[#5A6272]">
                4 · Today’s Schedule & Plan Health
              </h2>
              <span className="font-mono-data text-xs text-teal-700 bg-teal-50 border border-teal-200 px-2 py-0.5 rounded">
                {adherencePct}% adherence
              </span>
            </div>

            {studyPlan.shortfallHours > 0 && (
              <div className="mb-4 p-3 rounded-lg bg-rose-50 border border-rose-200 flex items-start gap-2.5">
                <AlertTriangle className="w-4 h-4 text-rose-700 shrink-0 mt-0.5" />
                <div className="text-xs text-rose-900">
                  <span className="font-semibold">
                    Capacity shortfall detected ({studyPlan.shortfallHours}h):
                  </span>{' '}
                  Required hours ({studyPlan.totalRequiredHours}h) exceed usable capacity (
                  {studyPlan.usableCapacityHours}h after {studyPlan.bufferHoursReserved}h buffer).{' '}
                  <button
                    onClick={() => setActiveTab('planner')}
                    className="underline font-medium cursor-pointer"
                  >
                    Review triage in Planner
                  </button>
                </div>
              </div>
            )}

            <div className="space-y-2.5">
              {todaySessions.length === 0 ? (
                <p className="text-sm text-[#5A6272] py-4">
                  No sessions scheduled for today. Adjust daily study hours in the Exam Planner.
                </p>
              ) : (
                todaySessions.map((sess) => {
                  const t = topicMap.get(sess.topicId);
                  const s = subjectMap.get(sess.subjectId);
                  if (!t || !s) return null;

                  return (
                    <div
                      key={sess.id}
                      className={`p-3 rounded-lg border transition-colors ${
                        sess.status === 'completed'
                          ? 'bg-teal-50/40 border-teal-200'
                          : sess.status === 'missed'
                          ? 'bg-rose-50/40 border-rose-200 opacity-75'
                          : 'bg-[#FAF9F5] border-[#E6E3DA]'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-2 text-xs text-[#5A6272] font-mono-data">
                            <Clock className="w-3 h-3" />
                            <span>{sess.slotLabel}</span>
                            <span>·</span>
                            <span style={{ color: s.color }} className="font-semibold">
                              {s.code}
                            </span>
                          </div>
                          <div className="text-sm font-semibold text-[#171B26] mt-0.5">
                            {t.name}
                          </div>
                          <div className="flex items-center gap-1.5 text-[11px] text-[#5A6272] mt-1">
                            <FileText className="w-3 h-3 shrink-0" />
                            <span className="truncate max-w-[230px]">{sess.linkedResourceRef}</span>
                          </div>
                        </div>

                        {sess.status === 'scheduled' ? (
                          <div className="flex items-center gap-1.5 shrink-0">
                            <button
                              onClick={() => completeSession(sess.id)}
                              title="Mark session completed"
                              className="px-2 py-1 rounded bg-teal-600 hover:bg-teal-700 text-white text-xs font-medium cursor-pointer"
                            >
                              Done
                            </button>
                            <button
                              onClick={() => markSessionMissed(sess.id)}
                              title="Simulate missing this session (triggers replanning)"
                              className="px-2 py-1 rounded bg-white hover:bg-rose-50 border border-[#E6E3DA] text-rose-700 text-xs font-medium cursor-pointer"
                            >
                              Missed
                            </button>
                          </div>
                        ) : (
                          <span
                            className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded ${
                              sess.status === 'completed'
                                ? 'text-teal-800 bg-teal-100'
                                : 'text-rose-800 bg-rose-100'
                            }`}
                          >
                            <CheckCircle2 className="w-3 h-3" />
                            {sess.status === 'completed' ? 'Done' : 'Missed'}
                          </span>
                        )}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          <div className="mt-4 pt-3 border-t border-[#EFECE5] text-xs text-[#5A6272] flex items-center justify-between">
            <span className="flex items-center gap-1.5 truncate">
              <CalendarClock className="w-3.5 h-3.5 shrink-0 text-[#3D5AFE]" />
              <span className="truncate">{studyPlan.replanSummary}</span>
            </span>
          </div>
        </section>
      </div>
    </div>
  );
};
