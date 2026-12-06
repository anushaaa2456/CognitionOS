import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import {
  BootstrapResponse,
  apiAddExam,
  apiCompleteSession,
  apiConfirmDocumentMapping,
  apiConfirmQuestionMapping,
  apiCreateSubject,
  apiCreateTopic,
  apiDeleteAccount,
  apiGenerateTopicStudyAid,
  apiMissSession,
  apiResetDemo,
  apiSeedDemo,
  apiSimulateDecay,
  apiSubmitQuickResponse,
  apiUpdateExamDays,
  apiUpdatePreferences,
  apiUpdatePyqQuestion,
  apiUploadAndAnalysePyq,
  apiUploadDocument,
  ensureDemoSessionAndBootstrap,
  fetchBootstrap,
  getStoredToken,
  isBackendHealthy,
  login as apiLogin,
  register as apiRegister,
  setStoredToken,
} from '../api/client';
import {
  DEFAULT_PREFERENCES,
  INITIAL_DOCUMENTS,
  INITIAL_EXAMS,
  INITIAL_LEARNER_STATES,
  INITIAL_PAPERS,
  INITIAL_QUESTIONS,
  INITIAL_RESPONSE_HISTORY,
  INITIAL_SUBJECTS,
  INITIAL_TOPICS,
} from '../data/mockDataset';
import { applyAssessmentResponse, simulateRetentionDecay } from '../engines/cognitive';
import { generateAdaptiveSchedule } from '../engines/scheduler';
import { computeTopicPriorities } from '../engines/scoring';
import {
  AcademicDocument,
  CognitiveQuestionType,
  Exam,
  ExamQuestion,
  LearnerResponseRecord,
  LearnerTopicState,
  QuestionPaper,
  StudyPlanResult,
  StudySession,
  Subject,
  SyllabusTopic,
  TopicPriorityBreakdown,
  UserPreferences,
} from '../types/cognition';

export type ActiveTab =
  | 'today'
  | 'subjects'
  | 'copilot'
  | 'planner'
  | 'assessment'
  | 'knowledgemap'
  | 'settings';

export type BackendMode = 'checking' | 'live' | 'offline';
export type ThemeMode = 'light' | 'dark';

const THEME_STORAGE_KEY = 'cognitionos_theme';

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
}

interface PersistedState {
  preferences: UserPreferences;
  subjects: Subject[];
  exams: Exam[];
  topics: SyllabusTopic[];
  documents: AcademicDocument[];
  papers: QuestionPaper[];
  questions: ExamQuestion[];
  learnerStates: LearnerTopicState[];
  responseHistory: LearnerResponseRecord[];
  sessions: StudySession[];
  planVersion: number;
  replanReason: string;
}

const STORAGE_KEY = 'cognitionos_prototype_state_v1';

interface CognitionContextValue extends PersistedState {
  activeTab: ActiveTab;
  setActiveTab: (tab: ActiveTab) => void;
  theme: ThemeMode;
  setTheme: (theme: ThemeMode) => void;
  toggleTheme: () => void;
  selectedSubjectId: string;
  setSelectedSubjectId: (id: string) => void;
  focusedTopicId: string | null;
  setFocusedTopicId: (id: string | null) => void;
  priorities: TopicPriorityBreakdown[];
  studyPlan: StudyPlanResult;
  backendMode: BackendMode;
  isSyncing: boolean;
  lastApiError: string | null;
  clearApiError: () => void;
  currentUser: AuthUser | null;
  authModalOpen: boolean;
  setAuthModalOpen: (open: boolean) => void;
  reconnectBackend: () => Promise<void>;
  // Auth actions
  loginUser: (email: string, password: string) => Promise<void>;
  registerUser: (email: string, password: string, fullName: string) => Promise<void>;
  loginDemoUser: () => Promise<void>;
  signOut: () => void;
  deleteCurrentAccount: () => Promise<void>;
  seedDemoWorkspace: () => Promise<void>;
  // Academic & adaptive actions
  createSubject: (params: {
    code: string;
    name: string;
    semester: string;
    credits: number;
    color: string;
    description: string;
  }) => Promise<void>;
  createTopic: (params: {
    subjectId: string;
    unitName: string;
    name: string;
    description: string;
    estimatedDifficulty: 1 | 2 | 3 | 4 | 5;
    estimatedHours: number;
    syllabusRelevance: number;
    prerequisiteIds: string[];
    initialProficiency: number;
  }) => Promise<void>;
  completeSession: (sessionId: string) => void;
  markSessionMissed: (sessionId: string) => void;
  confirmDocumentMapping: (docId: string, topicId: string, reassignedTopicId?: string) => void;
  confirmQuestionMapping: (questionId: string, oldTopicId: string, newTopicId?: string) => void;
  uploadMockResource: (params: {
    subjectId: string;
    fileName: string;
    fileType: 'PDF' | 'PPTX' | 'Scanned Notes';
    topicId: string;
    isPyq?: boolean;
    year?: number;
    fileObj?: File | null;
  }) => void;
  submitAssessmentAnswer: (params: {
    questionId: string;
    topicId: string;
    cognitiveType: CognitiveQuestionType;
    isCorrect: boolean;
    confidencePercent: number;
    hintsUsed: number;
    responseTimeSeconds: number;
  }) => void;
  updatePreferences: (next: Partial<UserPreferences>) => void;
  updateExamDays: (examId: string, daysUntil: number) => void;
  addExam: (exam: Omit<Exam, 'id'>) => void;
  simulateDecayDays: (days: number) => void;
  resetDemoData: () => void;
  launchTopicPractice: (topicId: string) => void;
  generateTopicStudyAid: (topicId: string) => Promise<void>;
  updatePyqQuestion: (
    questionId: string,
    updates: { questionText?: string; marks?: number; cognitiveType?: CognitiveQuestionType }
  ) => Promise<void>;
}

const CognitionContext = createContext<CognitionContextValue | null>(null);

function createInitialPersistedState(): PersistedState {
  const priorities = computeTopicPriorities(
    INITIAL_TOPICS,
    INITIAL_EXAMS,
    INITIAL_PAPERS,
    INITIAL_QUESTIONS,
    INITIAL_LEARNER_STATES,
    DEFAULT_PREFERENCES.weights
  );
  const initialPlan = generateAdaptiveSchedule({
    topics: INITIAL_TOPICS,
    priorities,
    exams: INITIAL_EXAMS,
    documents: INITIAL_DOCUMENTS,
    learnerStates: INITIAL_LEARNER_STATES,
    preferences: DEFAULT_PREFERENCES,
    previousSessions: [],
    planVersion: 1,
    replanReason: 'Initial schedule generated from 3 exams, 10 documents, and 10 PYQs.',
  });

  return {
    preferences: DEFAULT_PREFERENCES,
    subjects: INITIAL_SUBJECTS,
    exams: INITIAL_EXAMS,
    topics: INITIAL_TOPICS,
    documents: INITIAL_DOCUMENTS,
    papers: INITIAL_PAPERS,
    questions: INITIAL_QUESTIONS,
    learnerStates: INITIAL_LEARNER_STATES,
    responseHistory: INITIAL_RESPONSE_HISTORY,
    sessions: initialPlan.sessions,
    planVersion: 1,
    replanReason: initialPlan.replanSummary,
  };
}

function loadState(): PersistedState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw) as PersistedState;
  } catch {
    // Fallback
  }
  return createInitialPersistedState();
}

export const CognitionProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [state, setState] = useState<PersistedState>(loadState);
  const [activeTab, setActiveTab] = useState<ActiveTab>('today');
  const [theme, setTheme] = useState<ThemeMode>(() => {
    try {
      return localStorage.getItem(THEME_STORAGE_KEY) === 'dark' ? 'dark' : 'light';
    } catch {
      return 'light';
    }
  });
  const [selectedSubjectId, setSelectedSubjectId] = useState<string>('subj-signals');
  const [focusedTopicId, setFocusedTopicId] = useState<string | null>('sig-laplace');
  const [backendMode, setBackendMode] = useState<BackendMode>('checking');
  const [isSyncing, setIsSyncing] = useState(false);
  const [lastApiError, setLastApiError] = useState<string | null>(null);
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [serverPriorities, setServerPriorities] = useState<TopicPriorityBreakdown[] | null>(null);
  const [serverPlanMeta, setServerPlanMeta] = useState<StudyPlanResult | null>(null);

  const applyBootstrap = useCallback((boot: BootstrapResponse, preferSubjectId?: string) => {
    setCurrentUser(boot.user);
    setState({
      preferences: boot.preferences,
      subjects: boot.subjects,
      exams: boot.exams,
      topics: boot.topics,
      documents: boot.documents,
      papers: boot.papers,
      questions: boot.questions,
      learnerStates: boot.learnerStates,
      responseHistory: boot.responseHistory,
      sessions: boot.studyPlan.sessions,
      planVersion: boot.studyPlan.version,
      replanReason: boot.studyPlan.replanSummary,
    });
    setServerPriorities(boot.priorities);
    setServerPlanMeta(boot.studyPlan);
    setSelectedSubjectId((prev) => {
      if (preferSubjectId && boot.subjects.some((s) => s.id === preferSubjectId)) {
        return preferSubjectId;
      }
      return boot.subjects.some((s) => s.id === prev) ? prev : boot.subjects[0]?.id ?? '';
    });
    setFocusedTopicId((prev) =>
      boot.topics.some((t) => t.id === prev) ? prev : boot.priorities[0]?.topicId ?? null
    );
    setBackendMode('live');
    setLastApiError(null);
  }, []);

  const reconnectBackend = useCallback(async () => {
    setIsSyncing(true);
    try {
      const ok = await isBackendHealthy();
      if (!ok) {
        setBackendMode('offline');
        setServerPriorities(null);
        setServerPlanMeta(null);
        return;
      }
      let boot: BootstrapResponse;
      if (getStoredToken()) {
        try {
          boot = await fetchBootstrap();
        } catch {
          setStoredToken(null);
          boot = await ensureDemoSessionAndBootstrap();
        }
      } else {
        boot = await ensureDemoSessionAndBootstrap();
      }
      applyBootstrap(boot);
    } catch (err) {
      setBackendMode('offline');
      setLastApiError(err instanceof Error ? err.message : 'Backend unavailable');
    } finally {
      setIsSyncing(false);
    }
  }, [applyBootstrap]);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    try {
      localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Ignore storage errors
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      meta.setAttribute('content', theme === 'dark' ? '#0B0F17' : '#F6F5F1');
    }
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  }, []);

  useEffect(() => {
    void reconnectBackend();
  }, [reconnectBackend]);

  useEffect(() => {
    if (backendMode === 'offline') {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
      } catch {
        // Ignore
      }
    }
  }, [state, backendMode]);

  const runLiveAction = useCallback(
    async (action: () => Promise<string | void>) => {
      setIsSyncing(true);
      setLastApiError(null);
      try {
        const preferredSubject = await action();
        const boot = await fetchBootstrap();
        applyBootstrap(boot, typeof preferredSubject === 'string' ? preferredSubject : undefined);
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'API request failed';
        setLastApiError(msg);
        throw err;
      } finally {
        setIsSyncing(false);
      }
    },
    [applyBootstrap]
  );

  const loginUser = async (email: string, password: string) => {
    await runLiveAction(async () => {
      await apiLogin(email, password);
    });
    setAuthModalOpen(false);
    setActiveTab('today');
  };

  const registerUser = async (email: string, password: string, fullName: string) => {
    await runLiveAction(async () => {
      await apiRegister(email, password, fullName);
    });
    setAuthModalOpen(false);
    setActiveTab('today');
  };

  const loginDemoUser = async () => {
    if (backendMode !== 'live') {
      if (state.subjects.length === 0) {
        resetDemoData();
      }
      setAuthModalOpen(false);
      setActiveTab('today');
      return;
    }
    setIsSyncing(true);
    setLastApiError(null);
    try {
      const boot = await ensureDemoSessionAndBootstrap();
      applyBootstrap(boot);
      setAuthModalOpen(false);
      setActiveTab('today');
    } catch (err) {
      setLastApiError(err instanceof Error ? err.message : 'Demo login failed');
    } finally {
      setIsSyncing(false);
    }
  };

  const signOut = () => {
    setStoredToken(null);
    setCurrentUser(null);
    if (backendMode === 'live') {
      setState({
        preferences: DEFAULT_PREFERENCES,
        subjects: [],
        exams: [],
        topics: [],
        documents: [],
        papers: [],
        questions: [],
        learnerStates: [],
        responseHistory: [],
        sessions: [],
        planVersion: 1,
        replanReason: 'Signed out.',
      });
      setServerPriorities([]);
      setServerPlanMeta(null);
      setAuthModalOpen(true);
    }
  };

  const deleteCurrentAccount = async () => {
    if (backendMode !== 'live') return;
    setIsSyncing(true);
    try {
      await apiDeleteAccount();
      signOut();
    } catch (err) {
      setLastApiError(err instanceof Error ? err.message : 'Failed to delete account');
    } finally {
      setIsSyncing(false);
    }
  };

  const seedDemoWorkspace = async () => {
    if (backendMode === 'live') {
      await runLiveAction(() => apiSeedDemo());
      return;
    }
    resetDemoData();
  };

  const localPriorities = useMemo(
    () =>
      computeTopicPriorities(
        state.topics,
        state.exams,
        state.papers,
        state.questions,
        state.learnerStates,
        state.preferences.weights
      ),
    [state.topics, state.exams, state.papers, state.questions, state.learnerStates, state.preferences.weights]
  );

  const localStudyPlan = useMemo(
    () =>
      generateAdaptiveSchedule({
        topics: state.topics,
        priorities: localPriorities,
        exams: state.exams,
        documents: state.documents,
        learnerStates: state.learnerStates,
        preferences: state.preferences,
        previousSessions: state.sessions,
        planVersion: state.planVersion,
        replanReason: state.replanReason,
      }),
    [
      state.topics,
      localPriorities,
      state.exams,
      state.documents,
      state.learnerStates,
      state.preferences,
      state.sessions,
      state.planVersion,
      state.replanReason,
    ]
  );

  const priorities = backendMode === 'live' && serverPriorities ? serverPriorities : localPriorities;
  const studyPlan = backendMode === 'live' && serverPlanMeta ? serverPlanMeta : localStudyPlan;

  const replanLocalWith = (
    updater: (prev: PersistedState) => Omit<PersistedState, 'sessions' | 'planVersion' | 'replanReason'> & {
      sessionsOverride?: StudySession[];
      replanReason: string;
    }
  ) => {
    setState((prev) => {
      const updated = updater(prev);
      const nextPriorities = computeTopicPriorities(
        updated.topics,
        updated.exams,
        updated.papers,
        updated.questions,
        updated.learnerStates,
        updated.preferences.weights
      );
      const nextVersion = prev.planVersion + 1;
      const plan = generateAdaptiveSchedule({
        topics: updated.topics,
        priorities: nextPriorities,
        exams: updated.exams,
        documents: updated.documents,
        learnerStates: updated.learnerStates,
        preferences: updated.preferences,
        previousSessions: updated.sessionsOverride ?? prev.sessions,
        planVersion: nextVersion,
        replanReason: updated.replanReason,
      });

      return {
        ...updated,
        sessions: plan.sessions,
        planVersion: nextVersion,
        replanReason: updated.replanReason,
      };
    });
  };

  const createSubject = async (params: {
    code: string;
    name: string;
    semester: string;
    credits: number;
    color: string;
    description: string;
  }) => {
    if (backendMode === 'live') {
      await runLiveAction(async () => {
        const res = await apiCreateSubject(params);
        return res.id;
      });
      return;
    }
    const newId = `subj-${Date.now()}`;
    replanLocalWith((prev) => ({
      ...prev,
      subjects: [...prev.subjects, { id: newId, ...params }],
      replanReason: `Added subject ${params.code} · ${params.name}.`,
    }));
    setSelectedSubjectId(newId);
  };

  const createTopic = async (params: {
    subjectId: string;
    unitName: string;
    name: string;
    description: string;
    estimatedDifficulty: 1 | 2 | 3 | 4 | 5;
    estimatedHours: number;
    syllabusRelevance: number;
    prerequisiteIds: string[];
    initialProficiency: number;
  }) => {
    if (backendMode === 'live') {
      await runLiveAction(async () => {
        await apiCreateTopic(params);
        return params.subjectId;
      });
      return;
    }
    const newId = `topic-${Date.now()}`;
    const newTopic: SyllabusTopic = {
      id: newId,
      subjectId: params.subjectId,
      unitName: params.unitName,
      name: params.name,
      description: params.description,
      estimatedDifficulty: params.estimatedDifficulty,
      estimatedHours: params.estimatedHours,
      syllabusRelevance: params.syllabusRelevance,
      prerequisiteIds: params.prerequisiteIds,
      coverageStatus: 'missing',
      summaryNotes: [],
    };
    const newState: LearnerTopicState = {
      topicId: newId,
      proficiency: params.initialProficiency,
      retention: 0.85,
      confidenceCalibration: 0,
      definitionCorrect: 0,
      definitionTotal: 0,
      applicationCorrect: 0,
      applicationTotal: 0,
      evidenceSource: 'self_reported',
      evidenceCount: 0,
      daysSinceLastPractice: 0,
      hoursCompleted: 0,
    };
    replanLocalWith((prev) => ({
      ...prev,
      topics: [...prev.topics, newTopic],
      learnerStates: [...prev.learnerStates, newState],
      replanReason: `Added syllabus topic "${params.name}" and recalculated schedule.`,
    }));
  };

  const completeSession = (sessionId: string) => {
    if (backendMode === 'live') {
      void runLiveAction(() => apiCompleteSession(sessionId, 60)).catch(() => {});
      return;
    }
    replanLocalWith((prev) => {
      const target = prev.sessions.find((s) => s.id === sessionId);
      const topicName = prev.topics.find((t) => t.id === target?.topicId)?.name ?? 'topic';
      const nextSessions = prev.sessions.map((s) =>
        s.id === sessionId ? { ...s, status: 'completed' as const } : s
      );
      const nextStates = prev.learnerStates.map((ls) =>
        target && ls.topicId === target.topicId
          ? {
              ...ls,
              hoursCompleted: Number((ls.hoursCompleted + target.durationMinutes / 60).toFixed(2)),
              retention: Math.min(0.97, Number((ls.retention + 0.08).toFixed(2))),
              daysSinceLastPractice: 0,
            }
          : ls
      );
      return {
        ...prev,
        learnerStates: nextStates,
        sessionsOverride: nextSessions,
        replanReason: `Completed ${topicName} session; preserved progress and updated remaining hours.`,
      };
    });
  };

  const markSessionMissed = (sessionId: string) => {
    if (backendMode === 'live') {
      void runLiveAction(() => apiMissSession(sessionId)).catch(() => {});
      return;
    }
    replanLocalWith((prev) => {
      const target = prev.sessions.find((s) => s.id === sessionId);
      const topicName = prev.topics.find((t) => t.id === target?.topicId)?.name ?? 'topic';
      const nextSessions = prev.sessions.map((s) =>
        s.id === sessionId ? { ...s, status: 'missed' as const } : s
      );
      return {
        ...prev,
        sessionsOverride: nextSessions,
        replanReason: `Marked ${topicName} session as missed; reallocated deficit across upcoming capacity.`,
      };
    });
  };

  const confirmDocumentMapping = (docId: string, topicId: string, reassignedTopicId?: string) => {
    if (backendMode === 'live') {
      void runLiveAction(() => apiConfirmDocumentMapping(docId, topicId, reassignedTopicId)).catch(() => {});
      return;
    }
    setState((prev) => {
      const targetTopicId = reassignedTopicId ?? topicId;
      const nextDocs = prev.documents.map((doc) =>
        doc.id !== docId
          ? doc
          : {
              ...doc,
              topicMappings: doc.topicMappings.map((m) =>
                m.topicId === topicId
                  ? { ...m, topicId: targetTopicId, confidence: 0.96, userVerified: true }
                  : m
              ),
            }
      );
      const nextTopics = prev.topics.map((t) =>
        t.id === targetTopicId && t.coverageStatus === 'missing'
          ? { ...t, coverageStatus: 'partial' as const }
          : t
      );
      return { ...prev, documents: nextDocs, topics: nextTopics };
    });
  };

  const confirmQuestionMapping = (questionId: string, oldTopicId: string, newTopicId?: string) => {
    if (backendMode === 'live') {
      void runLiveAction(() => apiConfirmQuestionMapping(questionId, oldTopicId, newTopicId)).catch(() => {});
      return;
    }
    setState((prev) => {
      const targetTopicId = newTopicId ?? oldTopicId;
      const nextQuestions = prev.questions.map((q) =>
        q.id !== questionId
          ? q
          : {
              ...q,
              topicMappings: q.topicMappings.map((m) =>
                m.topicId === oldTopicId
                  ? { ...m, topicId: targetTopicId, confidence: 0.95, userVerified: true }
                  : m
              ),
            }
      );
      return { ...prev, questions: nextQuestions };
    });
  };

  const uploadMockResource = (params: {
    subjectId: string;
    fileName: string;
    fileType: 'PDF' | 'PPTX' | 'Scanned Notes';
    topicId: string;
    isPyq?: boolean;
    year?: number;
    fileObj?: File | null;
  }) => {
    if (backendMode === 'live') {
      const topicName = state.topics.find((t) => t.id === params.topicId)?.name ?? 'topic';
      const uploadFile =
        params.fileObj ??
        new File(
          [
            params.isPyq
              ? `Q1. Explain key theorems and derive results for ${topicName}. [12 marks]`
              : `${topicName}\nExtracted lecture notes covering core definitions and derivations for ${topicName}.`,
          ],
          params.fileName.endsWith('.pdf') || params.fileName.endsWith('.pptx')
            ? `${params.fileName.replace(/\.[^/.]+$/, '')}.txt`
            : params.fileName,
          { type: 'text/plain' }
        );
      void runLiveAction(async () => {
        if (params.isPyq) {
          await apiUploadAndAnalysePyq(params.subjectId, params.year ?? 2025, uploadFile);
        } else {
          await apiUploadDocument(params.subjectId, uploadFile);
          await new Promise((r) => setTimeout(r, 350));
        }
      }).catch(() => {});
      return;
    }

    replanLocalWith((prev) => {
      const topic = prev.topics.find((t) => t.id === params.topicId);
      if (params.isPyq) {
        const paperId = `pyq-custom-${Date.now()}`;
        const newPaper: QuestionPaper = {
          id: paperId,
          subjectId: params.subjectId,
          title: params.fileName.replace(/\.[^/.]+$/, ''),
          year: params.year ?? 2025,
          maxPaperMarks: 100,
          totalAvailableMarks: 115,
          extractionStatus: 'clean_text',
        };
        const newQ: ExamQuestion = {
          id: `q-custom-${Date.now()}`,
          paperId,
          subjectId: params.subjectId,
          sourceType: 'pyq',
          questionText: `Newly extracted ${params.year ?? 2025} PYQ problem on ${topic?.name ?? 'syllabus topic'}.`,
          marks: 14,
          questionFormat: 'Numerical',
          cognitiveType: 'application',
          difficulty: 4,
          topicMappings: [{ topicId: params.topicId, marksShare: 14, confidence: 0.89, userVerified: true }],
        };
        return {
          ...prev,
          papers: [newPaper, ...prev.papers],
          questions: [newQ, ...prev.questions],
          replanReason: `Ingested PYQ "${params.fileName}" and updated priority weights for ${topic?.name ?? 'topic'}.`,
        };
      }

      const newDoc: AcademicDocument = {
        id: `doc-custom-${Date.now()}`,
        subjectId: params.subjectId,
        fileName: params.fileName,
        fileType: params.fileType,
        pageCount: 22,
        extractionStatus: params.fileType === 'Scanned Notes' ? 'partial_ocr' : 'clean_text',
        extractionQualityPercent: params.fileType === 'Scanned Notes' ? 68 : 94,
        uploadedAt: '2026-11-29',
        topicMappings: [
          { topicId: params.topicId, pageReference: 'pp. 1–22', confidence: 0.91, userVerified: true },
        ],
      };

      const nextTopics = prev.topics.map((t) =>
        t.id === params.topicId ? { ...t, coverageStatus: 'covered' as const } : t
      );

      return {
        ...prev,
        documents: [newDoc, ...prev.documents],
        topics: nextTopics,
        replanReason: `Uploaded "${params.fileName}" — syllabus gap closed for ${topic?.name ?? 'topic'}.`,
      };
    });
  };

  const submitAssessmentAnswer = (params: {
    questionId: string;
    topicId: string;
    cognitiveType: CognitiveQuestionType;
    isCorrect: boolean;
    confidencePercent: number;
    hintsUsed: number;
    responseTimeSeconds: number;
  }) => {
    if (backendMode === 'live') {
      void runLiveAction(() => apiSubmitQuickResponse(params)).catch(() => {});
      return;
    }
    replanLocalWith((prev) => {
      const nextStates = applyAssessmentResponse(prev.learnerStates, params);
      const record: LearnerResponseRecord = {
        id: `resp-${Date.now()}`,
        questionId: params.questionId,
        topicId: params.topicId,
        cognitiveType: params.cognitiveType,
        isCorrect: params.isCorrect,
        confidencePercent: params.confidencePercent,
        hintsUsed: params.hintsUsed,
        responseTimeSeconds: params.responseTimeSeconds,
        timestamp: 'Just now',
      };
      const topicName = prev.topics.find((t) => t.id === params.topicId)?.name ?? 'topic';
      const outcomeLabel = params.isCorrect ? 'correct' : 'incorrect';
      return {
        ...prev,
        learnerStates: nextStates,
        responseHistory: [record, ...prev.responseHistory],
        replanReason: `Updated ${topicName} after ${outcomeLabel} ${params.cognitiveType} response (${params.confidencePercent}% confidence).`,
      };
    });
  };

  const updatePreferences = (next: Partial<UserPreferences>) => {
    if (backendMode === 'live') {
      void runLiveAction(() => apiUpdatePreferences(next)).catch(() => {});
      return;
    }
    replanLocalWith((prev) => ({
      ...prev,
      preferences: { ...prev.preferences, ...next },
      replanReason: 'Recalculated priorities & timetable from updated availability or scoring weights.',
    }));
  };

  const updateExamDays = (examId: string, daysUntil: number) => {
    if (backendMode === 'live') {
      void runLiveAction(() => apiUpdateExamDays(examId, daysUntil)).catch(() => {});
      return;
    }
    replanLocalWith((prev) => ({
      ...prev,
      exams: prev.exams.map((e) => (e.id === examId ? { ...e, daysUntil } : e)),
      replanReason: `Updated exam countdown (${daysUntil} days remaining) and recomputed urgency scores.`,
    }));
  };

  const addExam = (exam: Omit<Exam, 'id'>) => {
    if (backendMode === 'live') {
      void runLiveAction(() => apiAddExam(exam)).catch(() => {});
      return;
    }
    replanLocalWith((prev) => ({
      ...prev,
      exams: [...prev.exams, { ...exam, id: `exam-${Date.now()}` }],
      replanReason: `Added "${exam.name}" (${exam.daysUntil}d) and integrated it into schedule.`,
    }));
  };

  const simulateDecayDays = (days: number) => {
    if (backendMode === 'live') {
      void runLiveAction(() => apiSimulateDecay(days)).catch(() => {});
      return;
    }
    replanLocalWith((prev) => ({
      ...prev,
      learnerStates: simulateRetentionDecay(prev.learnerStates, days),
      replanReason: `Simulated +${days} days retention decay; spaced revision sessions reprioritized.`,
    }));
  };

  const resetDemoData = () => {
    if (backendMode === 'live') {
      void runLiveAction(() => apiResetDemo()).catch(() => {});
      return;
    }
    localStorage.removeItem(STORAGE_KEY);
    setState(createInitialPersistedState());
  };

  const launchTopicPractice = (topicId: string) => {
    const topic = state.topics.find((t) => t.id === topicId);
    if (topic) setSelectedSubjectId(topic.subjectId);
    setFocusedTopicId(topicId);
    setActiveTab('assessment');
  };

  const generateTopicStudyAid = async (topicId: string) => {
    if (backendMode === 'live') {
      await runLiveAction(async () => {
        await apiGenerateTopicStudyAid(topicId);
      });
      return;
    }
    setState((prev) => ({
      ...prev,
      topics: prev.topics.map((t) =>
        t.id === topicId && t.summaryNotes.length === 0
          ? {
              ...t,
              summaryNotes: [
                {
                  text: `AI baseline overview (offline fallback): ${t.description || t.name}`,
                  provenance: 'ai_explanation' as const,
                  citation: 'Offline fallback — connect FastAPI for PDF extraction',
                },
              ],
            }
          : t
      ),
    }));
  };

  const updatePyqQuestion = async (
    questionId: string,
    updates: { questionText?: string; marks?: number; cognitiveType?: CognitiveQuestionType }
  ) => {
    if (backendMode === 'live') {
      await runLiveAction(() => apiUpdatePyqQuestion(questionId, updates));
      return;
    }
    setState((prev) => ({
      ...prev,
      questions: prev.questions.map((q) =>
        q.id === questionId
          ? {
              ...q,
              questionText: updates.questionText ?? q.questionText,
              marks: updates.marks ?? q.marks,
              cognitiveType: updates.cognitiveType ?? q.cognitiveType,
            }
          : q
      ),
    }));
  };

  return (
    <CognitionContext.Provider
      value={{
        ...state,
        activeTab,
        setActiveTab,
        theme,
        setTheme,
        toggleTheme,
        selectedSubjectId,
        setSelectedSubjectId,
        focusedTopicId,
        setFocusedTopicId,
        priorities,
        studyPlan,
        backendMode,
        isSyncing,
        lastApiError,
        clearApiError: () => setLastApiError(null),
        currentUser,
        authModalOpen,
        setAuthModalOpen,
        reconnectBackend,
        loginUser,
        registerUser,
        loginDemoUser,
        signOut,
        deleteCurrentAccount,
        seedDemoWorkspace,
        createSubject,
        createTopic,
        completeSession,
        markSessionMissed,
        confirmDocumentMapping,
        confirmQuestionMapping,
        uploadMockResource,
        submitAssessmentAnswer,
        updatePreferences,
        updateExamDays,
        addExam,
        simulateDecayDays,
        resetDemoData,
        launchTopicPractice,
        generateTopicStudyAid,
        updatePyqQuestion,
      }}
    >
      {children}
    </CognitionContext.Provider>
  );
};

export function useCognition() {
  const ctx = useContext(CognitionContext);
  if (!ctx) throw new Error('useCognition must be used inside CognitionProvider');
  return ctx;
}
