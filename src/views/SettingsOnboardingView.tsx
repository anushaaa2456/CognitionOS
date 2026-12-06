import React, { useState } from 'react';
import { Download, LogOut, Moon, Plus, RotateCcw, Settings, Sliders, Sun, Trash2, UserCheck } from 'lucide-react';
import { useCognition } from '../state/CognitionContext';

export const SettingsOnboardingView: React.FC = () => {
  const {
    theme,
    setTheme,
    preferences,
    subjects,
    exams,
    topics,
    learnerStates,
    updatePreferences,
    updateExamDays,
    addExam,
    resetDemoData,
    currentUser,
    backendMode,
    setAuthModalOpen,
    signOut,
    deleteCurrentAccount,
  } = useCognition();

  const [newExamName, setNewExamName] = useState('');
  const [newExamSubjectId, setNewExamSubjectId] = useState(subjects[0]?.id ?? '');
  const [newExamDays, setNewExamDays] = useState(5);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const subjectMap = new Map(subjects.map((s) => [s.id, s]));
  const w = preferences.weights;

  const handleAddExam = (e: React.FormEvent) => {
    e.preventDefault();
    const targetSubjId = newExamSubjectId || subjects[0]?.id || '';
    if (!newExamName.trim() || !targetSubjId) return;
    const subjTopics = topics.filter((t) => t.subjectId === targetSubjId).map((t) => t.id);
    addExam({
      subjectId: targetSubjId,
      name: newExamName.trim(),
      examType: 'Quiz',
      daysUntil: newExamDays,
      totalMarks: 30,
      weightPercent: 20,
      scopedTopicIds: subjTopics.slice(0, 2),
    });
    setNewExamName('');
  };

  const handleExportJson = () => {
    const payload = {
      exportedAt: new Date().toISOString(),
      preferences,
      exams,
      learnerStates,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'cognitionos-learner-export.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Academic Profile & Exam Setup */}
      <section className="lg:col-span-6 bg-white rounded-xl border border-[#E6E3DA] p-5 space-y-5">
        <div>
          <h2 className="text-base font-semibold text-[#171B26] flex items-center gap-2">
            <Settings className="w-4 h-4 text-[#3D5AFE]" />
            Academic Setup & Examination Deadlines
          </h2>
          <p className="text-xs text-[#5A6272] mt-0.5">
            Adjust exam countdowns or add a new quiz to watch urgency Uᵢ and timetables recompute.
          </p>
        </div>

        {/* Theme / Appearance Setting */}
        <div className="p-3.5 rounded-xl bg-[#FAF9F5] border border-[#E6E3DA] flex items-center justify-between gap-3">
          <div>
            <div className="text-xs font-semibold text-[#171B26]">Appearance Theme</div>
            <div className="text-[11px] text-[#5A6272]">
              Switch between Warm Paper Light and Obsidian Dark mode
            </div>
          </div>
          <div className="inline-flex p-1 rounded-lg bg-white border border-[#E6E3DA] gap-1 shrink-0">
            <button
              type="button"
              onClick={() => setTheme('light')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium cursor-pointer transition-colors ${
                theme === 'light'
                  ? 'bg-[#171B26] text-white'
                  : 'text-[#5A6272] hover:text-[#171B26]'
              }`}
            >
              <Sun className="w-3.5 h-3.5" />
              Light
            </button>
            <button
              type="button"
              onClick={() => setTheme('dark')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium cursor-pointer transition-colors ${
                theme === 'dark'
                  ? 'bg-[#171B26] text-white'
                  : 'text-[#5A6272] hover:text-[#171B26]'
              }`}
            >
              <Moon className="w-3.5 h-3.5" />
              Dark
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <div>
            <label className="block text-[#5A6272] mb-1">Student Name</label>
            <input
              value={preferences.studentName}
              onChange={(e) => updatePreferences({ studentName: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA]"
            />
          </div>
          <div>
            <label className="block text-[#5A6272] mb-1">Program / Semester</label>
            <input
              value={preferences.institution}
              onChange={(e) => updatePreferences({ institution: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA]"
            />
          </div>
        </div>

        <div className="space-y-3 pt-2 border-t border-[#EFECE5]">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#5A6272]">
            Active Exams (Drag Countdown)
          </h3>
          {exams.map((exam) => (
            <div
              key={exam.id}
              className="p-3 rounded-lg bg-[#FAF9F5] border border-[#E6E3DA] space-y-2"
            >
              <div className="flex justify-between text-xs">
                <span className="font-semibold text-[#171B26]">
                  {subjectMap.get(exam.subjectId)?.code} · {exam.name}
                </span>
                <span className="font-mono-data font-semibold text-[#3D5AFE]">
                  {exam.daysUntil} days left
                </span>
              </div>
              <input
                type="range"
                min={1}
                max={21}
                value={exam.daysUntil}
                onChange={(e) => updateExamDays(exam.id, Number(e.target.value))}
                className="w-full accent-[#3D5AFE]"
              />
            </div>
          ))}
        </div>

        <form onSubmit={handleAddExam} className="pt-3 border-t border-[#EFECE5] space-y-2.5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#5A6272]">
            Add Assessment / Exam
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
            <input
              placeholder="e.g. Signals Quiz 2"
              value={newExamName}
              onChange={(e) => setNewExamName(e.target.value)}
              className="px-3 py-2 rounded-lg border border-[#E6E3DA]"
            />
            <select
              value={newExamSubjectId || subjects[0]?.id || ''}
              onChange={(e) => setNewExamSubjectId(e.target.value)}
              className="px-2.5 py-2 rounded-lg border border-[#E6E3DA] bg-white"
            >
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code}
                </option>
              ))}
            </select>
            <div className="flex gap-2">
              <input
                type="number"
                min={1}
                max={30}
                value={newExamDays}
                onChange={(e) => setNewExamDays(Number(e.target.value))}
                className="w-16 px-2.5 py-2 rounded-lg border border-[#E6E3DA]"
              />
              <button
                type="submit"
                className="flex-1 inline-flex items-center justify-center gap-1 px-3 py-2 rounded-lg bg-[#171B26] text-white font-medium cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" /> Add
              </button>
            </div>
          </div>
        </form>
      </section>

      {/* Transparent Scoring Formula Config + Data Privacy Controls */}
      <section className="lg:col-span-6 space-y-5">
        <div className="bg-white rounded-xl border border-[#E6E3DA] p-5 space-y-4">
          <div>
            <h2 className="text-base font-semibold text-[#171B26] flex items-center gap-2">
              <Sliders className="w-4 h-4 text-[#3D5AFE]" />
              Priority Scoring Weights (PRD Section 6)
            </h2>
            <p className="text-xs text-[#5A6272] mt-0.5 font-mono-data">
              Pᵢ = wF·Fᵢ + wM·Mᵢ + wR·Rᵢ + wS·Sᵢ · · · Uᵢ = exp(-Dᵢ / τ)
            </p>
          </div>

          <div className="space-y-3 text-xs">
            {[
              { key: 'wF' as const, label: 'Frequency Weight (wF)', val: w.wF, max: 0.6 },
              { key: 'wM' as const, label: 'Marks Share Weight (wM)', val: w.wM, max: 0.6 },
              { key: 'wR' as const, label: 'Year Recurrence Weight (wR)', val: w.wR, max: 0.6 },
              { key: 'wS' as const, label: 'Syllabus Relevance Weight (wS)', val: w.wS, max: 0.6 },
            ].map((item) => (
              <div key={item.key}>
                <div className="flex justify-between mb-1">
                  <span className="text-[#5A6272]">{item.label}</span>
                  <span className="font-mono-data font-semibold text-[#171B26]">
                    {item.val.toFixed(2)}
                  </span>
                </div>
                <input
                  type="range"
                  min={0.05}
                  max={item.max}
                  step={0.05}
                  value={item.val}
                  onChange={(e) =>
                    updatePreferences({
                      weights: { ...w, [item.key]: Number(e.target.value) },
                    })
                  }
                  className="w-full accent-[#3D5AFE]"
                />
              </div>
            ))}

            <div>
              <div className="flex justify-between mb-1">
                <span className="text-[#5A6272]">Urgency Decay Constant (τ days)</span>
                <span className="font-mono-data font-semibold text-[#171B26]">{w.tauDays}d</span>
              </div>
              <input
                type="range"
                min={3}
                max={15}
                step={1}
                value={w.tauDays}
                onChange={(e) =>
                  updatePreferences({
                    weights: { ...w, tauDays: Number(e.target.value) },
                  })
                }
                className="w-full accent-[#3D5AFE]"
              />
            </div>
          </div>
        </div>

        {/* Privacy, Export & Reset (PRD Section 13) */}
        <div className="bg-white rounded-xl border border-[#E6E3DA] p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[#171B26] flex items-center gap-2">
                <UserCheck className="w-4 h-4 text-[#0D9488]" />
                Account, Data Export & Reset
              </h3>
              <p className="text-xs text-[#5A6272] mt-0.5">
                {backendMode === 'live' && currentUser
                  ? `Signed in as ${currentUser.full_name} (${currentUser.email})`
                  : 'Running in local browser storage mode'}
              </p>
            </div>
            <button
              onClick={() => setAuthModalOpen(true)}
              className="px-3 py-1.5 rounded-lg bg-[#171B26] text-white text-xs font-medium cursor-pointer"
            >
              Switch / Register Account
            </button>
          </div>

          <div className="flex flex-wrap gap-2.5 pt-1">
            <button
              onClick={handleExportJson}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-[#F6F5F1] hover:bg-[#ECE9E0] border border-[#E6E3DA] text-xs font-medium text-[#171B26] cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
              Export Learner Data (JSON)
            </button>
            <button
              onClick={resetDemoData}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-amber-50 hover:bg-amber-100 border border-amber-200 text-xs font-medium text-amber-800 cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Reset Demo Semester
            </button>
            {backendMode === 'live' && currentUser && (
              <>
                <button
                  onClick={signOut}
                  className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white hover:bg-[#F6F5F1] border border-[#E6E3DA] text-xs font-medium text-[#171B26] cursor-pointer"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  Sign Out
                </button>
                {!confirmDelete ? (
                  <button
                    onClick={() => setConfirmDelete(true)}
                    className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-rose-50 hover:bg-rose-100 border border-rose-200 text-xs font-medium text-rose-800 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    Delete Account
                  </button>
                ) : (
                  <button
                    onClick={() => {
                      setConfirmDelete(false);
                      void deleteCurrentAccount();
                    }}
                    className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-medium cursor-pointer"
                  >
                    Confirm Permanent Delete
                  </button>
                )}
              </>
            )}
          </div>
        </div>
      </section>
    </div>
  );
};
