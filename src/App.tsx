import React from 'react';
import {
  BookOpen,
  Bot,
  Calendar,
  Compass,
  GitBranch,
  LayoutDashboard,
  Moon,
  Settings,
  Sparkles,
  Sun,
  UserCircle2,
} from 'lucide-react';
import { HAS_REMOTE_API } from './api/client';
import { AuthModal } from './components/AuthModal';
import { ActiveTab, CognitionProvider, useCognition } from './state/CognitionContext';
import { AssessmentCognitiveView } from './views/AssessmentCognitiveView';
import { ExamPlannerView } from './views/ExamPlannerView';
import { KnowledgeMapView } from './views/KnowledgeMapView';
import { SettingsOnboardingView } from './views/SettingsOnboardingView';
import { StudyCopilotView } from './views/StudyCopilotView';
import { SubjectsDocsPyqView } from './views/SubjectsDocsPyqView';
import { TodayView } from './views/TodayView';

const NAV_ITEMS: { id: ActiveTab; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'today', label: 'Today & Adaptive Study', icon: LayoutDashboard },
  { id: 'subjects', label: 'Subjects, Docs & PYQs', icon: BookOpen },
  { id: 'copilot', label: 'Study Copilot', icon: Bot },
  { id: 'planner', label: 'Exam Planner', icon: Calendar },
  { id: 'assessment', label: 'Assessment & Profile', icon: Compass },
  { id: 'knowledgemap', label: 'Knowledge Map', icon: GitBranch },
  { id: 'settings', label: 'Setup & Weights', icon: Settings },
];

const CognitionShell: React.FC = () => {
  const {
    activeTab,
    setActiveTab,
    theme,
    toggleTheme,
    preferences,
    studyPlan,
    backendMode,
    isSyncing,
    lastApiError,
    clearApiError,
    currentUser,
    setAuthModalOpen,
    reconnectBackend,
  } = useCognition();

  return (
    <div className="min-h-screen flex flex-col bg-[#F6F5F1] text-[#171B26]">
      {/* Top Academic Header */}
      <header className="sticky top-0 z-30 bg-[#FFFFFF]/95 backdrop-blur-xs border-b border-[#E6E3DA]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6">
          <div className="h-14 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <img
                src="/favicon.svg"
                alt="CognitionOS symbol"
                className="w-8 h-8 rounded-lg shadow-xs shrink-0"
              />
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-sm tracking-tight text-[#171B26]">
                    CognitionOS
                  </span>
                  <span className="text-[10px] font-mono-data px-1.5 py-0.5 rounded bg-indigo-50 text-[#3D5AFE] border border-indigo-200">
                    v1.0
                  </span>
                </div>
                <div className="text-[11px] text-[#5A6272] hidden sm:block">
                  {currentUser?.full_name ?? preferences.studentName} · {preferences.institution}
                </div>
              </div>
            </div>

            <div className="flex items-center gap-2 text-xs">
              <button
                onClick={() => void reconnectBackend()}
                title={
                  lastApiError
                    ? `API error: ${lastApiError}`
                    : HAS_REMOTE_API
                    ? 'Click to sync with FastAPI backend'
                    : 'Running standalone client-side engines in browser localStorage'
                }
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-mono-data cursor-pointer transition-colors ${
                  backendMode === 'live'
                    ? 'bg-teal-50 border-teal-200 text-teal-800'
                    : 'bg-slate-100 border-slate-200 text-slate-700 hover:bg-slate-200'
                }`}
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    isSyncing
                      ? 'bg-amber-500 animate-pulse'
                      : backendMode === 'live'
                      ? 'bg-teal-600'
                      : 'bg-slate-500'
                  }`}
                />
                {backendMode === 'live'
                  ? isSyncing
                    ? 'Syncing API…'
                    : 'FastAPI Live'
                  : backendMode === 'checking'
                  ? 'Connecting…'
                  : HAS_REMOTE_API
                  ? 'Local Fallback'
                  : 'Demo Mode'}
              </button>
              <span className="hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#FAF9F5] border border-[#E6E3DA] font-mono-data text-[#5A6272]">
                <Sparkles className="w-3 h-3 text-[#3D5AFE]" />
                Plan v{studyPlan.version} · {preferences.dailyAvailableHours}h/day
              </span>
              <button
                type="button"
                onClick={toggleTheme}
                aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
                title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
                className="inline-flex items-center justify-center w-7 h-7 rounded-full bg-[#F6F5F1] hover:bg-[#ECE9E0] border border-[#E6E3DA] text-[#171B26] cursor-pointer transition-colors"
              >
                {theme === 'dark' ? (
                  <Sun className="w-3.5 h-3.5 text-amber-400" />
                ) : (
                  <Moon className="w-3.5 h-3.5 text-[#5A6272]" />
                )}
              </button>
              <button
                onClick={() => setAuthModalOpen(true)}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#F6F5F1] hover:bg-[#ECE9E0] border border-[#E6E3DA] text-[#171B26] font-medium cursor-pointer"
              >
                <UserCircle2 className="w-3.5 h-3.5 text-[#3D5AFE]" />
                <span className="hidden sm:inline">
                  {currentUser
                    ? currentUser.email === 'aarav@cognitionos.edu'
                      ? 'Demo (Switch / Register)'
                      : currentUser.email.split('@')[0]
                    : HAS_REMOTE_API
                    ? 'Sign In / Register'
                    : 'Demo Workspace'}
                </span>
              </button>
            </div>
          </div>

          {/* 6-View Consolidated Navigation */}
          <nav aria-label="Primary navigation" className="flex items-center gap-1 overflow-x-auto pb-2">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors cursor-pointer ${
                    active
                      ? 'bg-[#171B26] text-white'
                      : 'text-[#5A6272] hover:text-[#171B26] hover:bg-[#EFECE5]'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  {item.label}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        {lastApiError && (
          <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-900 flex items-center justify-between gap-2">
            <span>{lastApiError}</span>
            <button onClick={clearApiError} className="underline font-medium cursor-pointer">
              Dismiss
            </button>
          </div>
        )}
        {activeTab === 'today' && <TodayView />}
        {activeTab === 'subjects' && <SubjectsDocsPyqView />}
        {activeTab === 'copilot' && <StudyCopilotView />}
        {activeTab === 'planner' && <ExamPlannerView />}
        {activeTab === 'assessment' && <AssessmentCognitiveView />}
        {activeTab === 'knowledgemap' && <KnowledgeMapView />}
        {activeTab === 'settings' && <SettingsOnboardingView />}
      </main>

      <AuthModal />

      <footer className="border-t border-[#E6E3DA] bg-white/60 py-3 px-4 text-center text-[11px] text-[#5A6272]">
        CognitionOS · Measure before inferring. Explain before recommending. Evaluate before claiming improvement.
      </footer>
    </div>
  );
};

export function App() {
  return (
    <CognitionProvider>
      <CognitionShell />
    </CognitionProvider>
  );
}

export default App;
