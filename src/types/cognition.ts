export type EvidenceSource = 'self_reported' | 'assessed';
export type DocumentExtractionStatus = 'clean_text' | 'partial_ocr' | 'needs_manual_tagging';
export type ProvenanceType = 'uploaded_source' | 'external_reference' | 'ai_explanation';
export type CognitiveQuestionType = 'definition' | 'conceptual' | 'numerical' | 'application';
export type ActivityType = 'concept_study' | 'application_practice' | 'spaced_revision' | 'mock_assessment';
export type SessionStatus = 'scheduled' | 'completed' | 'missed';
export type CoverageStatus = 'covered' | 'partial' | 'missing';

export interface ScoringWeights {
  wF: number; // Historical frequency
  wM: number; // Marks contribution
  wR: number; // Recurrence across papers
  wS: number; // Syllabus relevance
  tauDays: number; // Urgency decay constant
  coverageFloor: number; // Minimum priority floor for unstudied syllabus topics
}

export interface UserPreferences {
  studentName: string;
  institution: string;
  semesterLabel: string;
  dailyAvailableHours: number;
  bufferPercent: number;
  preferredBlockMinutes: number;
  freezeNext24Hours: boolean;
  weights: ScoringWeights;
}

export interface Subject {
  id: string;
  code: string;
  name: string;
  semester: string;
  credits: number;
  color: string; // Hex accent
  description: string;
}

export interface Exam {
  id: string;
  subjectId: string;
  name: string;
  examType: 'End-Semester' | 'Midterm' | 'Quiz';
  daysUntil: number;
  totalMarks: number;
  weightPercent: number;
  scopedTopicIds: string[];
}

export interface SyllabusTopic {
  id: string;
  subjectId: string;
  unitName: string;
  name: string;
  description: string;
  estimatedDifficulty: 1 | 2 | 3 | 4 | 5;
  estimatedHours: number;
  syllabusRelevance: number; // S_i in [0, 1]
  prerequisiteIds: string[];
  coverageStatus: CoverageStatus;
  summaryNotes: {
    text: string;
    provenance: ProvenanceType;
    citation: string;
  }[];
}

export interface AcademicDocument {
  id: string;
  subjectId: string;
  fileName: string;
  fileType: 'PDF' | 'PPTX' | 'Scanned Notes';
  pageCount: number;
  extractionStatus: DocumentExtractionStatus;
  extractionQualityPercent: number;
  uploadedAt: string;
  topicMappings: {
    topicId: string;
    pageReference: string;
    confidence: number;
    userVerified: boolean;
  }[];
}

export interface QuestionPaper {
  id: string;
  subjectId: string;
  title: string;
  year: number;
  maxPaperMarks: number;
  totalAvailableMarks: number; // Handles "attempt any 5 of 8" optional sections
  extractionStatus: DocumentExtractionStatus;
}

export interface QuestionTopicMapping {
  topicId: string;
  marksShare: number;
  confidence: number;
  userVerified: boolean;
}

export interface ExamQuestion {
  id: string;
  paperId: string | null; // Nullable for generated/manual assessment items
  subjectId: string;
  sourceType: 'pyq' | 'document_generated' | 'manual';
  questionText: string;
  marks: number;
  questionFormat: 'Short Answer' | 'Long Derivation' | 'Numerical' | 'MCQ' | 'Case Design';
  cognitiveType: CognitiveQuestionType;
  difficulty: 1 | 2 | 3 | 4 | 5;
  topicMappings: QuestionTopicMapping[];
  // Interactive quiz fields
  options?: string[];
  correctOptionIndex?: number;
  hint?: string;
  solutionExplanation?: string;
  sourceCitation?: string;
}

export interface LearnerTopicState {
  topicId: string;
  proficiency: number; // K_i in [0, 1]
  retention: number; // R_ret in [0, 1]
  confidenceCalibration: number; // mean(confidence) - mean(correctness), >0 = overconfident
  definitionCorrect: number;
  definitionTotal: number;
  applicationCorrect: number;
  applicationTotal: number;
  evidenceSource: EvidenceSource;
  evidenceCount: number;
  daysSinceLastPractice: number;
  hoursCompleted: number;
}

export interface TopicPriorityBreakdown {
  topicId: string;
  F: number;
  M: number;
  R: number;
  S: number;
  P: number; // PYQ Priority Score
  effectiveMastery: number;
  G: number; // Knowledge Gap Score
  D: number; // Days until earliest scoped exam
  U: number; // Urgency
  Q: number; // Overall Priority Score
  papersAppearingIn: number;
  totalPapersInSubject: number;
  historicalMarksShare: number;
  lowConfidenceMappingCount: number;
  evidenceLevel: 'High' | 'Moderate' | 'Limited';
  prerequisitesMet: boolean;
  blockingPrerequisiteIds: string[];
  recommendedActivity: ActivityType;
  explanation: string;
}

export interface StudySession {
  id: string;
  dayOffset: number; // 0 = Today, 1 = Tomorrow, ...
  slotLabel: string;
  startHour: number;
  durationMinutes: number;
  topicId: string;
  subjectId: string;
  activityType: ActivityType;
  status: SessionStatus;
  frozen: boolean;
  linkedResourceRef: string;
  reason: string;
  priorityScoreAtScheduling: number;
}

export interface StudyPlanResult {
  version: number;
  generatedAt: string;
  sessions: StudySession[];
  totalRequiredHours: number;
  usableCapacityHours: number;
  bufferHoursReserved: number;
  shortfallHours: number;
  droppedOrDeferredTopicIds: string[];
  replanSummary: string;
}

export interface LearnerResponseRecord {
  id: string;
  questionId: string;
  topicId: string;
  cognitiveType: CognitiveQuestionType;
  isCorrect: boolean;
  confidencePercent: number;
  hintsUsed: number;
  responseTimeSeconds: number;
  timestamp: string;
}

export type RagProvenance =
  | 'uploaded_source'
  | 'web_fallback'
  | 'hybrid_notes_and_web'
  | 'ai_explanation';

export interface RagChatTurn {
  role: 'user' | 'assistant';
  content: string;
}

export interface RagCitation {
  kind: 'uploaded_note' | 'web_result';
  label: string;
  snippet: string;
  score?: number | null;
  url?: string | null;
}

export interface RagAskResponse {
  answer: string;
  provenance: RagProvenance;
  citations: RagCitation[];
  used_web_fallback: boolean;
  llm_provider: string;
  trace_steps: string[];
  indexed_chunk_count: number;
}

export interface RagStatusResponse {
  chroma_ready: boolean;
  indexed_chunk_count: number;
  llm_provider: string;
  llm_model: string;
  llm_configured: boolean;
  tavily_configured: boolean;
}
