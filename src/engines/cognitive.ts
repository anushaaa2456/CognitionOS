import { CognitiveQuestionType, LearnerResponseRecord, LearnerTopicState } from '../types/cognition';

/**
 * Updates a learner's topic proficiency, retention, confidence calibration,
 * and definition vs. application accuracy using transparent statistical baselines (PRD Section 3.4 & 10).
 */
export function applyAssessmentResponse(
  states: LearnerTopicState[],
  params: {
    topicId: string;
    cognitiveType: CognitiveQuestionType;
    isCorrect: boolean;
    confidencePercent: number;
    hintsUsed: number;
  }
): LearnerTopicState[] {
  const { topicId, cognitiveType, isCorrect, confidencePercent, hintsUsed } = params;
  const conf = confidencePercent / 100;
  // Penalize hint usage slightly on effective correctness score
  const effectiveOutcome = isCorrect ? Math.max(0.55, 1 - hintsUsed * 0.15) : 0;

  return states.map((s) => {
    if (s.topicId !== topicId) return s;

    // Exponentially weighted moving average (alpha = 0.28 for responsive adaptation)
    const alpha = s.evidenceCount === 0 ? 0.55 : 0.28;
    const newProficiency = Number(
      Math.max(0.05, Math.min(0.99, (1 - alpha) * s.proficiency + alpha * effectiveOutcome)).toFixed(3)
    );

    // Practicing refreshes retention; failure slightly reduces retention confidence
    const newRetention = Number(
      Math.max(0.35, Math.min(0.99, isCorrect ? Math.min(0.98, s.retention + 0.12) : s.retention * 0.92)).toFixed(3)
    );

    // Running calibration bias: confidence - outcome
    const sampleBias = conf - (isCorrect ? 1 : 0);
    const newCalibration = Number(
      ((1 - 0.3) * s.confidenceCalibration + 0.3 * sampleBias).toFixed(3)
    );

    const isDef = cognitiveType === 'definition' || cognitiveType === 'conceptual';
    const isApp = cognitiveType === 'application' || cognitiveType === 'numerical';

    return {
      ...s,
      proficiency: newProficiency,
      retention: newRetention,
      confidenceCalibration: newCalibration,
      definitionCorrect: s.definitionCorrect + (isDef && isCorrect ? 1 : 0),
      definitionTotal: s.definitionTotal + (isDef ? 1 : 0),
      applicationCorrect: s.applicationCorrect + (isApp && isCorrect ? 1 : 0),
      applicationTotal: s.applicationTotal + (isApp ? 1 : 0),
      evidenceSource: 'assessed',
      evidenceCount: s.evidenceCount + 1,
      daysSinceLastPractice: 0,
    };
  });
}

/**
 * Simulates exponential forgetting across topics based on elapsed days (Section 3.4 & 10).
 */
export function simulateRetentionDecay(states: LearnerTopicState[], extraDays: number): LearnerTopicState[] {
  return states.map((s) => {
    const newDays = s.daysSinceLastPractice + extraDays;
    // Higher proficiency decays slightly slower (stability factor)
    const stabilityDays = 10 + s.proficiency * 14;
    const decayed = Number(
      Math.max(0.25, s.retention * Math.exp(-extraDays / stabilityDays)).toFixed(3)
    );
    return {
      ...s,
      retention: decayed,
      daysSinceLastPractice: newDays,
    };
  });
}

/**
 * Computes global learner definition vs application summary for the Cognitive Profile insight card.
 */
export function summarizeCognitiveInsights(
  states: LearnerTopicState[],
  history: LearnerResponseRecord[]
): {
  defCorrect: number;
  defTotal: number;
  appCorrect: number;
  appTotal: number;
  meanCalibrationBias: number;
  calibrationLabel: 'Overconfident' | 'Well-Calibrated' | 'Underconfident';
  headlineInsight: string;
} {
  let defCorrect = 0;
  let defTotal = 0;
  let appCorrect = 0;
  let appTotal = 0;
  let calSum = 0;
  let assessedCount = 0;

  for (const s of states) {
    defCorrect += s.definitionCorrect;
    defTotal += s.definitionTotal;
    appCorrect += s.applicationCorrect;
    appTotal += s.applicationTotal;
    if (s.evidenceCount > 0) {
      calSum += s.confidenceCalibration;
      assessedCount += 1;
    }
  }

  const meanCalibrationBias =
    history.length > 0 && assessedCount > 0 ? Number((calSum / assessedCount).toFixed(2)) : 0;

  let calibrationLabel: 'Overconfident' | 'Well-Calibrated' | 'Underconfident' = 'Well-Calibrated';
  if (meanCalibrationBias > 0.09) calibrationLabel = 'Overconfident';
  else if (meanCalibrationBias < -0.09) calibrationLabel = 'Underconfident';

  const defPct = defTotal > 0 ? Math.round((defCorrect / defTotal) * 100) : 0;
  const appPct = appTotal > 0 ? Math.round((appCorrect / appTotal) * 100) : 0;

  let headlineInsight = `You answered ${defCorrect} out of ${defTotal} definition/conceptual questions correctly (${defPct}%), vs. ${appCorrect} out of ${appTotal} application/numerical questions (${appPct}%).`;
  if (defPct - appPct >= 15) {
    headlineInsight += ' Application performance lags behind recall — prioritise worked derivations and numericals over passive rereading.';
  } else {
    headlineInsight += ' Recall and application performance are balanced; maintain spaced retrieval before exams.';
  }

  return {
    defCorrect,
    defTotal,
    appCorrect,
    appTotal,
    meanCalibrationBias,
    calibrationLabel,
    headlineInsight,
  };
}
