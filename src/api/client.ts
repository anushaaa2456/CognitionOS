import {
  AcademicDocument,
  CognitiveQuestionType,
  Exam,
  ExamQuestion,
  LearnerResponseRecord,
  LearnerTopicState,
  QuestionPaper,
  RagAskResponse,
  RagChatTurn,
  RagStatusResponse,
  StudyPlanResult,
  Subject,
  SyllabusTopic,
  TopicPriorityBreakdown,
  UserPreferences,
} from '../types/cognition';

const CONFIGURED_API_BASE = (import.meta as { env?: Record<string, string> }).env?.VITE_API_BASE_URL;
export const IS_LOCAL_HOST =
  typeof window !== 'undefined' &&
  (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1');

const API_BASE = CONFIGURED_API_BASE || (IS_LOCAL_HOST ? 'http://localhost:8000/api/v1' : '/api/v1');
export const HAS_REMOTE_API = Boolean(API_BASE);

const HEALTH_URL = API_BASE ? API_BASE.replace(/\/api\/v1\/?$/, '') + '/health' : '';
const TOKEN_STORAGE_KEY = 'cognitionos_auth_token';

export interface BootstrapResponse {
  user: { id: string; email: string; full_name: string };
  preferences: UserPreferences;
  subjects: Subject[];
  exams: Exam[];
  topics: SyllabusTopic[];
  documents: AcademicDocument[];
  papers: QuestionPaper[];
  questions: ExamQuestion[];
  learnerStates: LearnerTopicState[];
  responseHistory: LearnerResponseRecord[];
  priorities: TopicPriorityBreakdown[];
  studyPlan: StudyPlanResult;
}

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_STORAGE_KEY, token);
    else localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // ignore
  }
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  if (token) headers.set('Authorization', `Bearer ${token}`);
  if (!(init.body instanceof FormData) && !headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    const text = await res.text();
    try {
      const parsed = JSON.parse(text) as { detail?: string };
      if (parsed.detail) throw new Error(parsed.detail);
    } catch (e) {
      if (e instanceof Error && !text.startsWith('{')) throw e;
      if (e instanceof Error && e.message && !e.message.startsWith('Unexpected')) throw e;
    }
    throw new Error(`API ${res.status}: ${text}`);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export async function isBackendHealthy(): Promise<boolean> {
  if (!HEALTH_URL) return false;
  const controller = new AbortController();
  const timeoutMs = IS_LOCAL_HOST ? 1500 : 12000;
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(HEALTH_URL, { signal: controller.signal });
    return res.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

export async function login(email: string, password: string): Promise<string> {
  const data = await apiFetch<{ access_token: string }>('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  });
  setStoredToken(data.access_token);
  return data.access_token;
}

export async function register(
  email: string,
  password: string,
  fullName: string
): Promise<string> {
  const data = await apiFetch<{ access_token: string }>('/auth/register', {
    method: 'POST',
    body: JSON.stringify({ email, password, full_name: fullName }),
  });
  setStoredToken(data.access_token);
  return data.access_token;
}

export async function ensureDemoSessionAndBootstrap(): Promise<BootstrapResponse> {
  const demoEmail = 'aarav@cognitionos.edu';
  const demoPass = 'CognitionDemo123!';
  try {
    await login(demoEmail, demoPass);
  } catch {
    await register(demoEmail, demoPass, 'Aarav Mehta');
    await apiFetch('/syllabus/seed-demo', { method: 'POST' });
  }
  const boot = await fetchBootstrap();
  if (boot.subjects.length === 0) {
    await apiFetch('/syllabus/seed-demo', { method: 'POST' });
    return fetchBootstrap();
  }
  return boot;
}

export async function fetchBootstrap(): Promise<BootstrapResponse> {
  return apiFetch<BootstrapResponse>('/workspace/bootstrap');
}

export async function apiCompleteSession(sessionId: string, actualMinutes = 60): Promise<void> {
  await apiFetch(`/study-sessions/${sessionId}/complete`, {
    method: 'POST',
    body: JSON.stringify({ actual_minutes_spent: actualMinutes }),
  });
}

export async function apiMissSession(sessionId: string): Promise<void> {
  await apiFetch(`/study-sessions/${sessionId}/miss`, { method: 'POST' });
}

export async function apiConfirmDocumentMapping(
  docId: string,
  topicId: string,
  reassignedTopicId?: string
): Promise<void> {
  await apiFetch(`/documents/${docId}/confirm-mappings`, {
    method: 'POST',
    body: JSON.stringify({
      confirmations: [{ topic_id: topicId, reassigned_topic_id: reassignedTopicId ?? null }],
    }),
  });
}

export async function apiConfirmQuestionMapping(
  questionId: string,
  oldTopicId: string,
  newTopicId?: string
): Promise<void> {
  await apiFetch(`/pyq/questions/${questionId}/confirm-mappings`, {
    method: 'POST',
    body: JSON.stringify({
      old_topic_id: oldTopicId,
      new_topic_id: newTopicId ?? null,
    }),
  });
}

export async function apiUploadDocument(subjectId: string, file: File): Promise<void> {
  const form = new FormData();
  form.append('subject_id', subjectId);
  form.append('file', file);
  await apiFetch('/documents/upload', { method: 'POST', body: form });
}

export async function apiUploadAndAnalysePyq(
  subjectId: string,
  year: number,
  file: File
): Promise<void> {
  const form = new FormData();
  form.append('subject_id', subjectId);
  form.append('examination_year', String(year));
  form.append('total_marks', '100');
  form.append('total_available_marks', '120');
  form.append('file', file);
  const uploaded = await apiFetch<{ paper_id: string }>('/pyq/upload', {
    method: 'POST',
    body: form,
  });
  await apiFetch(`/pyq/${uploaded.paper_id}/analyse`, { method: 'POST' });
}

export async function apiSubmitQuickResponse(params: {
  questionId: string;
  topicId: string;
  cognitiveType: CognitiveQuestionType;
  isCorrect: boolean;
  confidencePercent: number;
  hintsUsed: number;
  responseTimeSeconds: number;
}): Promise<void> {
  await apiFetch('/assessments/quick-response', {
    method: 'POST',
    body: JSON.stringify({
      question_id: params.questionId,
      topic_id: params.topicId,
      cognitive_type: params.cognitiveType,
      is_correct: params.isCorrect,
      confidence_rating: params.confidencePercent,
      hints_used: params.hintsUsed,
      response_time_seconds: params.responseTimeSeconds,
    }),
  });
}

export async function apiUpdatePreferences(next: Partial<UserPreferences>): Promise<void> {
  const body: Record<string, unknown> = {};
  if (next.dailyAvailableHours !== undefined) body.daily_available_hours = next.dailyAvailableHours;
  if (next.bufferPercent !== undefined) body.buffer_percent = next.bufferPercent;
  if (next.preferredBlockMinutes !== undefined) body.preferred_block_minutes = next.preferredBlockMinutes;
  if (next.freezeNext24Hours !== undefined) body.freeze_next_24h = next.freezeNext24Hours;
  if (next.weights) {
    body.w_frequency = next.weights.wF;
    body.w_marks = next.weights.wM;
    body.w_recurrence = next.weights.wR;
    body.w_syllabus = next.weights.wS;
    body.tau_days = next.weights.tauDays;
    body.coverage_floor = next.weights.coverageFloor;
  }
  if (Object.keys(body).length > 0) {
    await apiFetch('/users/me/preferences', { method: 'PATCH', body: JSON.stringify(body) });
    await apiFetch('/study-plans/recalculate', { method: 'POST' });
  }
}

export async function apiUpdateExamDays(examId: string, daysUntil: number): Promise<void> {
  await apiFetch(`/exams/${examId}`, {
    method: 'PATCH',
    body: JSON.stringify({ days_until: daysUntil }),
  });
}

export async function apiAddExam(exam: Omit<Exam, 'id'>): Promise<void> {
  const examDate = new Date(Date.now() + exam.daysUntil * 86400 * 1000).toISOString();
  await apiFetch('/exams', {
    method: 'POST',
    body: JSON.stringify({
      subject_id: exam.subjectId,
      exam_name: exam.name,
      exam_date: examDate,
      exam_type: exam.examType,
      total_marks: exam.totalMarks,
      weight_percent: exam.weightPercent,
      scoped_topic_ids: exam.scopedTopicIds,
    }),
  });
  await apiFetch('/study-plans/recalculate', { method: 'POST' });
}

export async function apiSimulateDecay(days: number): Promise<void> {
  await apiFetch(`/cognitive-profile/simulate-decay?days=${days}`, { method: 'POST' });
  await apiFetch('/study-plans/recalculate', { method: 'POST' });
}

export async function apiResetDemo(): Promise<void> {
  await apiFetch('/syllabus/reset-demo', { method: 'POST' });
}

export async function apiSeedDemo(): Promise<void> {
  await apiFetch('/syllabus/seed-demo', { method: 'POST' });
}

export async function apiDeleteAccount(): Promise<void> {
  await apiFetch('/users/me', { method: 'DELETE' });
  setStoredToken(null);
}

export async function apiCreateSubject(params: {
  code: string;
  name: string;
  semester: string;
  credits: number;
  color: string;
  description: string;
}): Promise<{ id: string }> {
  return apiFetch<{ id: string }>('/subjects', {
    method: 'POST',
    body: JSON.stringify({
      code: params.code,
      subject_name: params.name,
      semester: params.semester,
      credits: params.credits,
      color_hex: params.color,
      description: params.description,
    }),
  });
}

export async function apiCreateTopic(params: {
  subjectId: string;
  unitName: string;
  name: string;
  description: string;
  estimatedDifficulty: number;
  estimatedHours: number;
  syllabusRelevance: number;
  prerequisiteIds: string[];
  initialProficiency: number;
}): Promise<{ id: string }> {
  const created = await apiFetch<{ id: string }>('/syllabus/topics', {
    method: 'POST',
    body: JSON.stringify({
      subject_id: params.subjectId,
      unit_name: params.unitName,
      topic_name: params.name,
      description: params.description,
      estimated_difficulty: params.estimatedDifficulty,
      estimated_hours: params.estimatedHours,
      syllabus_relevance: params.syllabusRelevance,
      prerequisite_ids: params.prerequisiteIds,
      initial_proficiency: params.initialProficiency,
    }),
  });
  await apiFetch('/study-plans/recalculate', { method: 'POST' });
  return created;
}

export async function apiGenerateTopicStudyAid(topicId: string): Promise<{ method: string }> {
  return apiFetch<{ method: string }>(`/syllabus/topics/${topicId}/generate-study-aid`, {
    method: 'POST',
  });
}

export interface DocumentPagesResponse {
  document_id: string;
  file_name: string;
  processing_status: string;
  extraction_quality_percent: number;
  pages: {
    page_number: number;
    extraction_method: string;
    extracted_text: string;
  }[];
}

export async function apiFetchDocumentPages(docId: string): Promise<DocumentPagesResponse> {
  return apiFetch<DocumentPagesResponse>(`/documents/${docId}/pages`);
}

export async function apiUpdatePyqQuestion(
  questionId: string,
  updates: {
    questionText?: string;
    marks?: number;
    cognitiveType?: CognitiveQuestionType;
  }
): Promise<void> {
  await apiFetch(`/pyq/questions/${questionId}`, {
    method: 'PATCH',
    body: JSON.stringify({
      question_text: updates.questionText,
      marks: updates.marks,
      cognitive_type: updates.cognitiveType,
    }),
  });
}

export async function apiFetchRagStatus(subjectId?: string): Promise<RagStatusResponse> {
  const qs = subjectId ? `?subject_id=${encodeURIComponent(subjectId)}` : '';
  return apiFetch<RagStatusResponse>(`/rag/status${qs}`);
}

export async function apiReindexRag(
  subjectId: string
): Promise<{ subject_id: string; indexed_chunks: number; subject_chunk_count: number }> {
  return apiFetch('/rag/reindex', {
    method: 'POST',
    body: JSON.stringify({ subject_id: subjectId }),
  });
}

export async function apiAskRag(params: {
  subjectId: string;
  question: string;
  topicId?: string | null;
  allowWebFallback?: boolean;
  chatHistory?: RagChatTurn[];
}): Promise<RagAskResponse> {
  return apiFetch<RagAskResponse>('/rag/ask', {
    method: 'POST',
    body: JSON.stringify({
      subject_id: params.subjectId,
      question: params.question,
      topic_id: params.topicId ?? null,
      allow_web_fallback: params.allowWebFallback ?? true,
      chat_history: params.chatHistory ?? [],
    }),
  });
}
