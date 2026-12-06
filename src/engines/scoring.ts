import {
  ActivityType,
  Exam,
  ExamQuestion,
  LearnerTopicState,
  QuestionPaper,
  ScoringWeights,
  SyllabusTopic,
  TopicPriorityBreakdown,
} from '../types/cognition';

/**
 * Computes transparent PYQ priority P_i, Knowledge Gap G_i, Exam Urgency U_i,
 * Overall Priority Q_i, evidence confidence, and prerequisite readiness.
 */
export function computeTopicPriorities(
  topics: SyllabusTopic[],
  exams: Exam[],
  papers: QuestionPaper[],
  questions: ExamQuestion[],
  learnerStates: LearnerTopicState[],
  weights: ScoringWeights
): TopicPriorityBreakdown[] {
  const stateByTopic = new Map(learnerStates.map((s) => [s.topicId, s]));
  const paperMap = new Map(papers.map((p) => [p.id, p]));

  // Pre-aggregate per-subject PYQ statistics
  const subjectPaperCounts = new Map<string, number>();
  for (const p of papers) {
    subjectPaperCounts.set(p.subjectId, (subjectPaperCounts.get(p.subjectId) ?? 0) + 1);
  }

  interface RawPyqStats {
    questionCount: number;
    normalizedMarksSum: number;
    paperIds: Set<string>;
    lowConfidenceCount: number;
    rawMarksSum: number;
  }

  const statsByTopic = new Map<string, RawPyqStats>();
  for (const t of topics) {
    statsByTopic.set(t.id, {
      questionCount: 0,
      normalizedMarksSum: 0,
      paperIds: new Set(),
      lowConfidenceCount: 0,
      rawMarksSum: 0,
    });
  }

  for (const q of questions) {
    if (q.sourceType !== 'pyq' || !q.paperId) continue;
    const paper = paperMap.get(q.paperId);
    const denom = paper ? Math.max(1, paper.totalAvailableMarks) : 100;

    for (const mapping of q.topicMappings) {
      const s = statsByTopic.get(mapping.topicId);
      if (!s) continue;
      s.questionCount += 1;
      s.rawMarksSum += mapping.marksShare;
      s.normalizedMarksSum += mapping.marksShare / denom;
      s.paperIds.add(q.paperId);
      if (mapping.confidence < 0.78 && !mapping.userVerified) {
        s.lowConfidenceCount += 1;
      }
    }
  }

  // Max values per subject for scaling F_i and M_i to [0, 1]
  const maxFreqBySubject = new Map<string, number>();
  const maxMarksBySubject = new Map<string, number>();
  const totalSubjectMarks = new Map<string, number>();

  for (const t of topics) {
    const s = statsByTopic.get(t.id)!;
    maxFreqBySubject.set(t.subjectId, Math.max(maxFreqBySubject.get(t.subjectId) ?? 1, s.questionCount));
    maxMarksBySubject.set(
      t.subjectId,
      Math.max(maxMarksBySubject.get(t.subjectId) ?? 0.01, s.normalizedMarksSum)
    );
    totalSubjectMarks.set(t.subjectId, (totalSubjectMarks.get(t.subjectId) ?? 0) + s.rawMarksSum);
  }

  return topics
    .map((topic) => {
      const stats = statsByTopic.get(topic.id)!;
      const totalPapers = Math.max(1, subjectPaperCounts.get(topic.subjectId) ?? 1);
      const maxFreq = Math.max(1, maxFreqBySubject.get(topic.subjectId) ?? 1);
      const maxMarks = Math.max(0.01, maxMarksBySubject.get(topic.subjectId) ?? 1);

      const F = Math.min(1, stats.questionCount / maxFreq);
      const M = Math.min(1, stats.normalizedMarksSum / maxMarks);
      const R = Math.min(1, stats.paperIds.size / totalPapers);
      const S = Math.max(0, Math.min(1, topic.syllabusRelevance));

      const weightSum = weights.wF + weights.wM + weights.wR + weights.wS || 1;
      const P =
        (weights.wF * F + weights.wM * M + weights.wR * R + weights.wS * S) / weightSum;

      const state = stateByTopic.get(topic.id);
      const K = state?.proficiency ?? 0.3;
      const retention = state?.retention ?? 0.8;

      // Refined mastery: retains spaced-revision urgency even when K is high
      const effectiveMastery = Math.max(0, Math.min(1, K * retention));
      const G = 1 - effectiveMastery;

      // Earliest exam scoped to this topic
      const scopedExams = exams.filter(
        (e) => e.subjectId === topic.subjectId && e.scopedTopicIds.includes(topic.id)
      );
      const relevantExams =
        scopedExams.length > 0
          ? scopedExams
          : exams.filter((e) => e.subjectId === topic.subjectId);

      const minExam = relevantExams.reduce<Exam | null>(
        (acc, curr) => (!acc || curr.daysUntil < acc.daysUntil ? curr : acc),
        null
      );

      const D = Math.max(0, minExam ? minExam.daysUntil : 14);
      const examWeightFactor = minExam ? 0.75 + 0.5 * (minExam.weightPercent / 100) : 1;
      const U = Math.min(1.25, Math.exp(-D / Math.max(1, weights.tauDays)) * examWeightFactor);

      // Coverage floor ensures unexamined syllabus topics aren't starved
      const unstudiedFloor =
        (state?.hoursCompleted ?? 0) < 0.25 ? weights.coverageFloor * S * U : 0;

      const Q = Math.max(unstudiedFloor, P * G * U);

      // Prerequisite readiness
      const blockingPrerequisiteIds = topic.prerequisiteIds.filter((preId) => {
        const preState = stateByTopic.get(preId);
        return (preState?.proficiency ?? 0) < 0.55;
      });
      const prerequisitesMet = blockingPrerequisiteIds.length === 0;

      // Recommended activity type based on cognitive profile
      const defAcc =
        state && state.definitionTotal > 0 ? state.definitionCorrect / state.definitionTotal : null;
      const appAcc =
        state && state.applicationTotal > 0 ? state.applicationCorrect / state.applicationTotal : null;

      let recommendedActivity: ActivityType = 'concept_study';
      if ((state?.hoursCompleted ?? 0) === 0 && topic.coverageStatus !== 'covered') {
        recommendedActivity = 'concept_study';
      } else if (defAcc !== null && appAcc !== null && appAcc < defAcc - 0.15) {
        recommendedActivity = 'application_practice';
      } else if (K >= 0.72 && retention < 0.82) {
        recommendedActivity = 'spaced_revision';
      } else if (K >= 0.72 && D <= 5) {
        recommendedActivity = 'mock_assessment';
      } else if (K >= 0.45) {
        recommendedActivity = 'application_practice';
      }

      // Evidence level (Section 6.5)
      const paperCount = stats.paperIds.size;
      const learnerEv = state?.evidenceCount ?? 0;
      let evidenceLevel: 'High' | 'Moderate' | 'Limited' = 'Limited';
      if (paperCount >= 3 && learnerEv >= 6 && stats.lowConfidenceCount === 0) {
        evidenceLevel = 'High';
      } else if (paperCount >= 2 || learnerEv >= 4) {
        evidenceLevel = 'Moderate';
      }

      // Human-readable explanation
      const reasons: string[] = [];
      if (P >= 0.65) {
        reasons.push(`high historical exam priority (${stats.paperIds.size}/${totalPapers} papers)`);
      }
      if (defAcc !== null && appAcc !== null && appAcc < defAcc - 0.15) {
        reasons.push(
          `application accuracy (${Math.round(appAcc * 100)}%) lags behind definitions (${Math.round(defAcc * 100)}%)`
        );
      } else if (G >= 0.55) {
        reasons.push(`large knowledge gap (${Math.round(G * 100)}%)`);
      }
      if (D <= 7) {
        reasons.push(`exam in ${D} day${D === 1 ? '' : 's'}`);
      }
      if (topic.coverageStatus === 'missing') {
        reasons.push('missing uploaded lecture PDFs (relying on syllabus baseline)');
      }

      const explanation =
        reasons.length > 0
          ? `Prioritised due to ${reasons.join(', ')}.`
          : `Scheduled to maintain syllabus coverage and retention (${Math.round(retention * 100)}%).`;

      const subjTotal = Math.max(1, totalSubjectMarks.get(topic.subjectId) ?? 1);
      const historicalMarksShare = Math.round((stats.rawMarksSum / subjTotal) * 100);

      return {
        topicId: topic.id,
        F,
        M,
        R,
        S,
        P,
        effectiveMastery,
        G,
        D,
        U,
        Q,
        papersAppearingIn: stats.paperIds.size,
        totalPapersInSubject: totalPapers,
        historicalMarksShare,
        lowConfidenceMappingCount: stats.lowConfidenceCount,
        evidenceLevel,
        prerequisitesMet,
        blockingPrerequisiteIds,
        recommendedActivity,
        explanation,
      };
    })
    .sort((a, b) => b.Q - a.Q);
}
