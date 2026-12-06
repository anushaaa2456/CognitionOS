import { describe, expect, it } from 'vitest';
import fixture from '../../../shared/contract_fixtures.json';
import { applyAssessmentResponse, simulateRetentionDecay } from '../cognitive';
import { generateAdaptiveSchedule } from '../scheduler';
import { computeTopicPriorities } from '../scoring';
import {
  Exam,
  ExamQuestion,
  LearnerTopicState,
  QuestionPaper,
  ScoringWeights,
  SyllabusTopic,
  UserPreferences,
} from '../../types/cognition';

describe('Shared TS/Python Contract & Adaptive Engine Suite', () => {
  it('matches Python scoring and scheduler outputs on shared contract_fixtures.json', () => {
    const priorities = computeTopicPriorities(
      fixture.topics as SyllabusTopic[],
      fixture.exams as Exam[],
      fixture.papers as QuestionPaper[],
      fixture.questions as ExamQuestion[],
      fixture.learnerStates as LearnerTopicState[],
      fixture.weights as ScoringWeights
    );

    expect(priorities[0].topicId).toBe(fixture.expected.topTopicId);

    const byId = new Map(priorities.map((p) => [p.topicId, p]));
    for (const [tid, exp] of Object.entries(fixture.expected.topicBreakdowns)) {
      const got = byId.get(tid)!;
      expect(got.P).toBeCloseTo(exp.P, 2);
      expect(got.G).toBeCloseTo(exp.G, 2);
      expect(got.U).toBeCloseTo(exp.U, 2);
      expect(got.Q).toBeCloseTo(exp.Q, 2);
      expect(got.recommendedActivity).toBe(exp.recommendedActivity);
    }

    const prefs: UserPreferences = {
      studentName: 'Contract Test',
      institution: 'Test',
      semesterLabel: 'Test',
      ...fixture.preferences,
      weights: fixture.weights,
    };

    const plan = generateAdaptiveSchedule({
      topics: fixture.topics as SyllabusTopic[],
      priorities,
      exams: fixture.exams as Exam[],
      documents: [],
      learnerStates: fixture.learnerStates as LearnerTopicState[],
      preferences: prefs,
      previousSessions: [],
      planVersion: 1,
      replanReason: 'contract',
    });

    expect(plan.totalRequiredHours).toBeCloseTo(fixture.expected.schedule.totalRequiredHours, 1);
    expect(plan.usableCapacityHours).toBeCloseTo(fixture.expected.schedule.usableCapacityHours, 1);
    expect(plan.shortfallHours).toBeCloseTo(fixture.expected.schedule.shortfallHours, 1);
    expect(plan.sessions[0].topicId).toBe(fixture.expected.schedule.firstDayTopicId);
  });

  it('prevents zero-collapse at 100% proficiency when retention decays and detects capacity shortfalls', () => {
    const masteredState: LearnerTopicState[] = [
      {
        ...(fixture.learnerStates[0] as LearnerTopicState),
        proficiency: 1.0,
        retention: 0.70,
      },
    ];
    const p = computeTopicPriorities(
      [fixture.topics[0] as SyllabusTopic],
      fixture.exams as Exam[],
      fixture.papers as QuestionPaper[],
      fixture.questions as ExamQuestion[],
      masteredState,
      fixture.weights as ScoringWeights
    );
    expect(p[0].G).toBeCloseTo(0.30, 2);
    expect(p[0].Q).toBeGreaterThan(0);

    // Constrained 1.0h/day triggers explicit shortfall reporting
    const priorities = computeTopicPriorities(
      fixture.topics as SyllabusTopic[],
      fixture.exams as Exam[],
      fixture.papers as QuestionPaper[],
      fixture.questions as ExamQuestion[],
      fixture.learnerStates as LearnerTopicState[],
      fixture.weights as ScoringWeights
    );
    const tightPlan = generateAdaptiveSchedule({
      topics: fixture.topics as SyllabusTopic[],
      priorities,
      exams: fixture.exams as Exam[],
      documents: [],
      learnerStates: fixture.learnerStates as LearnerTopicState[],
      preferences: {
        studentName: 'Tight',
        institution: 'Test',
        semesterLabel: 'Test',
        dailyAvailableHours: 1.0,
        bufferPercent: 20,
        preferredBlockMinutes: 60,
        freezeNext24Hours: false,
        weights: fixture.weights,
      },
      previousSessions: [],
      planVersion: 1,
      replanReason: 'tight',
    });
    expect(tightPlan.shortfallHours).toBeGreaterThan(0);
    expect(tightPlan.droppedOrDeferredTopicIds.length).toBeGreaterThan(0);
  });

  it('updates proficiency, calibration, and retention decay cleanly in cognitive engine', () => {
    const updated = applyAssessmentResponse(fixture.learnerStates as LearnerTopicState[], {
      topicId: 't-lap',
      cognitiveType: 'application',
      isCorrect: false,
      confidencePercent: 95,
      hintsUsed: 1,
    });
    const lap = updated.find((s) => s.topicId === 't-lap')!;
    expect(lap.proficiency).toBeLessThan(0.38);
    expect(lap.confidenceCalibration).toBeGreaterThan(0.24);
    expect(lap.applicationTotal).toBe(11);

    const decayed = simulateRetentionDecay(updated, 7);
    expect(decayed.find((s) => s.topicId === 't-lti')!.retention).toBeLessThan(0.86);
  });
});
