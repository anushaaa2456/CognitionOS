import React from 'react';
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Clock,
  Lock,
  RefreshCw,
  TimerReset,
  XCircle,
} from 'lucide-react';
import { ActivityBadge } from '../components/Badges';
import { useCognition } from '../state/CognitionContext';

export const ExamPlannerView: React.FC = () => {
  const {
    preferences,
    subjects,
    topics,
    studyPlan,
    updatePreferences,
    completeSession,
    markSessionMissed,
    simulateDecayDays,
    launchTopicPractice,
  } = useCognition();

  const subjectMap = new Map(subjects.map((s) => [s.id, s]));
  const topicMap = new Map(topics.map((t) => [t.id, t]));

  // Group sessions by day (0..9 shown cleanly in planner)
  const dayGroups = Array.from({ length: 10 }, (_, day) => ({
    dayOffset: day,
    label: day === 0 ? 'Today (Day 0)' : day === 1 ? 'Tomorrow (Day 1)' : `Day +${day}`,
    sessions: studyPlan.sessions.filter((s) => s.dayOffset === day),
  }));

  const nextScheduled = studyPlan.sessions.find((s) => s.status === 'scheduled');

  return (
    <div className="space-y-5">
      {/* Interactive Planner Controls */}
      <div className="bg-white rounded-xl border border-[#E6E3DA] p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-[#171B26] flex items-center gap-2">
              <Calendar className="w-4 h-4 text-[#3D5AFE]" />
              Adaptive Exam Timetable (Plan v{studyPlan.version})
            </h2>
            <p className="text-xs text-[#5A6272] mt-0.5">{studyPlan.replanSummary}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {nextScheduled && (
              <button
                onClick={() => markSessionMissed(nextScheduled.id)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 border border-rose-200 text-rose-800 text-xs font-medium cursor-pointer"
              >
                <XCircle className="w-3.5 h-3.5" />
                Simulate Missed Next Session
              </button>
            )}
            <button
              onClick={() => simulateDecayDays(4)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-50 hover:bg-amber-100 border border-amber-200 text-amber-800 text-xs font-medium cursor-pointer"
            >
              <TimerReset className="w-3.5 h-3.5" />
              Simulate +4d Retention Decay
            </button>
          </div>
        </div>

        {/* Sliders & Capacity Summary */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 pt-3 border-t border-[#EFECE5]">
          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-[#5A6272]">Daily Study Hours</span>
              <span className="font-mono-data font-semibold text-[#171B26]">
                {preferences.dailyAvailableHours}h/day
              </span>
            </div>
            <input
              type="range"
              min={1.5}
              max={9}
              step={0.5}
              value={preferences.dailyAvailableHours}
              onChange={(e) =>
                updatePreferences({ dailyAvailableHours: Number(e.target.value) })
              }
              className="w-full accent-[#3D5AFE]"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-[#5A6272]">Contingency Buffer</span>
              <span className="font-mono-data font-semibold text-[#171B26]">
                {preferences.bufferPercent}%
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={30}
              step={5}
              value={preferences.bufferPercent}
              onChange={(e) => updatePreferences({ bufferPercent: Number(e.target.value) })}
              className="w-full accent-[#3D5AFE]"
            />
          </div>

          <div className="flex items-center justify-between md:justify-start gap-3">
            <label className="flex items-center gap-2 text-xs text-[#171B26] cursor-pointer">
              <input
                type="checkbox"
                checked={preferences.freezeNext24Hours}
                onChange={(e) => updatePreferences({ freezeNext24Hours: e.target.checked })}
                className="rounded accent-[#3D5AFE]"
              />
              <span>Freeze Today (stability window)</span>
            </label>
          </div>

          <div className="bg-[#FAF9F5] rounded-lg border border-[#E6E3DA] px-3 py-2 flex items-center justify-between text-xs">
            <div>
              <div className="text-[#5A6272]">14-Day Capacity</div>
              <div className="font-mono-data font-semibold text-[#171B26]">
                {studyPlan.usableCapacityHours}h usable / {studyPlan.totalRequiredHours}h needed
              </div>
            </div>
            <RefreshCw className="w-4 h-4 text-[#5A6272]" />
          </div>
        </div>
      </div>

      {/* Explicit Shortfall Reporting (PRD Section 3.1 + Triage refinement) */}
      {studyPlan.shortfallHours > 0 ? (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-rose-700 shrink-0 mt-0.5" />
          <div className="text-xs text-rose-950 space-y-1">
            <div className="font-semibold text-sm">
              Explicit Time Shortfall: {studyPlan.shortfallHours} hours cannot fit before exam deadlines
            </div>
            <p>
              With {preferences.dailyAvailableHours}h/day and a {preferences.bufferPercent}% buffer,
              the constraint-aware greedy scheduler protected high-Qᵢ exam topics and deferred:{' '}
              <span className="font-semibold">
                {studyPlan.droppedOrDeferredTopicIds
                  .map((id) => topicMap.get(id)?.name ?? id)
                  .join(', ')}
              </span>
              . Increase daily hours or reduce buffer to recover these topics.
            </p>
          </div>
        </div>
      ) : (
        <div className="p-3.5 rounded-xl bg-teal-50 border border-teal-200 flex items-center gap-2.5 text-xs text-teal-900">
          <CheckCircle2 className="w-4 h-4 text-teal-700 shrink-0" />
          <span>
            <strong>Feasible plan:</strong> All {studyPlan.totalRequiredHours}h of estimated topic
            work fit within your {studyPlan.usableCapacityHours}h usable capacity ({studyPlan.bufferHoursReserved}h buffer preserved).
          </span>
        </div>
      )}

      {/* Day-by-Day Schedule Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {dayGroups.map((group) => (
          <div
            key={group.dayOffset}
            className="bg-white rounded-xl border border-[#E6E3DA] p-4 space-y-3"
          >
            <div className="flex items-center justify-between border-b border-[#EFECE5] pb-2">
              <h3 className="text-sm font-semibold text-[#171B26]">{group.label}</h3>
              <span className="font-mono-data text-xs text-[#5A6272]">
                {Number(
                  (
                    group.sessions
                      .filter((s) => s.status !== 'missed')
                      .reduce((sum, s) => sum + s.durationMinutes, 0) / 60
                  ).toFixed(1)
                )}
                h allocated
              </span>
            </div>

            {group.sessions.length === 0 ? (
              <p className="text-xs text-[#5A6272] py-3">
                No remaining study blocks needed or capacity exhausted before exam.
              </p>
            ) : (
              <div className="space-y-2.5">
                {group.sessions.map((sess) => {
                  const topic = topicMap.get(sess.topicId);
                  const subj = subjectMap.get(sess.subjectId);
                  if (!topic || !subj) return null;

                  return (
                    <div
                      key={sess.id}
                      className={`p-3 rounded-lg border text-xs space-y-1.5 ${
                        sess.status === 'completed'
                          ? 'bg-teal-50/40 border-teal-200'
                          : sess.status === 'missed'
                          ? 'bg-rose-50/50 border-rose-200 opacity-70'
                          : 'bg-[#FAF9F5] border-[#E6E3DA]'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 font-mono-data text-[#5A6272]">
                          <Clock className="w-3 h-3" />
                          <span>{sess.slotLabel}</span>
                          {sess.frozen && sess.status === 'scheduled' && (
                            <span
                              title="Locked by 24h stability window"
                              className="inline-flex items-center gap-0.5 text-[10px] text-slate-600 bg-slate-100 px-1.5 py-0.5 rounded"
                            >
                              <Lock className="w-2.5 h-2.5" /> Frozen
                            </span>
                          )}
                        </div>
                        <ActivityBadge type={sess.activityType} />
                      </div>

                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span
                            className="w-2 h-2 rounded-full shrink-0"
                            style={{ backgroundColor: subj.color }}
                          />
                          <button
                            onClick={() => launchTopicPractice(topic.id)}
                            className="text-sm font-semibold text-[#171B26] hover:text-[#3D5AFE] text-left cursor-pointer"
                          >
                            {topic.name}
                          </button>
                        </div>
                        <span className="font-mono-data text-[11px] text-[#5A6272]">
                          Qᵢ={sess.priorityScoreAtScheduling.toFixed(2)}
                        </span>
                      </div>

                      <p className="text-[11px] text-[#5A6272]">{sess.linkedResourceRef}</p>

                      {sess.status === 'scheduled' ? (
                        <div className="flex items-center justify-end gap-2 pt-1">
                          <button
                            onClick={() => completeSession(sess.id)}
                            className="px-2.5 py-1 rounded bg-teal-600 hover:bg-teal-700 text-white font-medium cursor-pointer"
                          >
                            Complete
                          </button>
                          <button
                            onClick={() => markSessionMissed(sess.id)}
                            className="px-2.5 py-1 rounded bg-white hover:bg-rose-50 border border-[#E6E3DA] text-rose-700 font-medium cursor-pointer"
                          >
                            Missed
                          </button>
                        </div>
                      ) : (
                        <div className="text-right font-semibold uppercase tracking-wide text-[10px]">
                          {sess.status === 'completed' ? (
                            <span className="text-teal-700">Completed</span>
                          ) : (
                            <span className="text-rose-700">Missed · Replanned</span>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};
