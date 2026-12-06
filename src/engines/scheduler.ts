import {
  AcademicDocument,
  ActivityType,
  Exam,
  LearnerTopicState,
  StudyPlanResult,
  StudySession,
  SyllabusTopic,
  TopicPriorityBreakdown,
  UserPreferences,
} from '../types/cognition';

/**
 * Constraint-aware greedy adaptive timetable generator (PRD Section 7 + stability & shortfall refinements).
 */
export function generateAdaptiveSchedule(params: {
  topics: SyllabusTopic[];
  priorities: TopicPriorityBreakdown[];
  exams: Exam[];
  documents: AcademicDocument[];
  learnerStates: LearnerTopicState[];
  preferences: UserPreferences;
  previousSessions: StudySession[];
  planVersion: number;
  replanReason: string;
}): StudyPlanResult {
  const {
    topics,
    priorities,
    exams,
    documents,
    learnerStates,
    preferences,
    previousSessions,
    planVersion,
    replanReason,
  } = params;

  const topicMap = new Map(topics.map((t) => [t.id, t]));
  const stateMap = new Map(learnerStates.map((s) => [s.topicId, s]));
  const priorityMap = new Map(priorities.map((p) => [p.topicId, p]));

  const HORIZON_DAYS = 14;
  const dailyTotalMinutes = Math.round(preferences.dailyAvailableHours * 60);
  const bufferMinutesPerDay = Math.round(dailyTotalMinutes * (preferences.bufferPercent / 100));
  const usableMinutesPerDay = Math.max(60, dailyTotalMinutes - bufferMinutesPerDay);
  const blockMin = preferences.preferredBlockMinutes;

  // Preserve completed sessions, missed markers, and (when freezeNext24Hours is enabled) Day 0 scheduled slots
  const preservedSessions: StudySession[] = previousSessions.filter((s) => {
    if (s.status === 'completed' || s.status === 'missed') return true;
    if (preferences.freezeNext24Hours && s.dayOffset === 0 && s.status === 'scheduled') {
      return true;
    }
    return false;
  });

  // Track already used minutes per day
  const usedMinutesPerDay = new Map<number, number>();
  for (let d = 0; d < HORIZON_DAYS; d++) usedMinutesPerDay.set(d, 0);

  const scheduledHoursForTopic = new Map<string, number>();
  for (const s of preservedSessions) {
    if (s.status !== 'missed') {
      usedMinutesPerDay.set(s.dayOffset, (usedMinutesPerDay.get(s.dayOffset) ?? 0) + s.durationMinutes);
    }
    if (s.status === 'scheduled') {
      scheduledHoursForTopic.set(
        s.topicId,
        (scheduledHoursForTopic.get(s.topicId) ?? 0) + s.durationMinutes / 60
      );
    }
  }

  // Calculate remaining effort required per topic
  interface TopicNeed {
    topic: SyllabusTopic;
    priority: TopicPriorityBreakdown;
    remainingHours: number;
    examDay: number;
  }

  const needs: TopicNeed[] = [];
  let totalRequiredHours = 0;

  for (const priority of priorities) {
    const topic = topicMap.get(priority.topicId);
    if (!topic) continue;
    const state = stateMap.get(topic.id);
    const doneHours = state?.hoursCompleted ?? 0;
    const alreadyQueuedHours = scheduledHoursForTopic.get(topic.id) ?? 0;

    // If application accuracy lags, boost required practice hours by 1h
    const defAcc =
      state && state.definitionTotal > 0 ? state.definitionCorrect / state.definitionTotal : null;
    const appAcc =
      state && state.applicationTotal > 0 ? state.applicationCorrect / state.applicationTotal : null;
    const extraRemedialHours =
      defAcc !== null && appAcc !== null && appAcc < defAcc - 0.15 ? 1.0 : 0;

    const targetHours = Math.max(
      0.5,
      topic.estimatedHours * (1 - (state?.proficiency ?? 0.25) * 0.45) + extraRemedialHours
    );
    const remaining = Math.max(0, Number((targetHours - doneHours - alreadyQueuedHours).toFixed(2)));
    totalRequiredHours += Math.max(0, targetHours - doneHours);

    if (remaining > 0.2) {
      const subjectExams = exams.filter(
        (e) => e.subjectId === topic.subjectId && e.scopedTopicIds.includes(topic.id)
      );
      const examDay =
        subjectExams.length > 0
          ? Math.min(...subjectExams.map((e) => e.daysUntil))
          : 13;

      needs.push({
        topic,
        priority,
        remainingHours: remaining,
        examDay,
      });
    }
  }

  // Build resource reference lookup
  const getResourceRef = (topicId: string): string => {
    for (const doc of documents) {
      const m = doc.topicMappings.find((x) => x.topicId === topicId);
      if (m) return `${doc.fileName} (${m.pageReference})`;
    }
    return 'No uploaded PDF — use syllabus guide / AI baseline';
  };

  // Greedy prerequisite-aware allocator
  const newSessions: StudySession[] = [...preservedSessions];
  const remainingMap = new Map(needs.map((n) => [n.topic.id, n.remainingHours]));
  const topicFirstScheduledDay = new Map<string, number>();

  for (const s of preservedSessions) {
    if (s.status !== 'missed') {
      const prev = topicFirstScheduledDay.get(s.topicId);
      if (prev === undefined || s.dayOffset < prev) {
        topicFirstScheduledDay.set(s.topicId, s.dayOffset);
      }
    }
  }

  let sessionCounter = 1;
  const allocatedHoursByTopic = new Map<string, number>(scheduledHoursForTopic);

  for (let day = 0; day < HORIZON_DAYS; day++) {
    let availableMin = usableMinutesPerDay - (usedMinutesPerDay.get(day) ?? 0);
    let currentHour = 17 + Math.floor((usedMinutesPerDay.get(day) ?? 0) / 60); // Evening/afternoon academic blocks

    while (availableMin >= Math.min(45, blockMin)) {
      const allocMin = Math.min(blockMin, availableMin);

      // Pick highest-marginal-priority eligible topic respecting prerequisites and syllabus breadth
      const candidates = needs
        .filter((n) => {
          const rem = remainingMap.get(n.topic.id) ?? 0;
          if (rem <= 0.15) return false;
          if (day >= n.examDay) return false;
          const prereqsReady = n.topic.prerequisiteIds.every((pid) => {
            const pState = stateMap.get(pid);
            if ((pState?.proficiency ?? 0) >= 0.5) return true;
            const pDay = topicFirstScheduledDay.get(pid);
            return pDay !== undefined && pDay <= day;
          });
          return prereqsReady;
        })
        .sort((a, b) => {
          const aBoost = a.examDay - day <= 2 ? 1.25 : 1;
          const bBoost = b.examDay - day <= 2 ? 1.25 : 1;
          const aMarginal = 1 / (1 + 0.65 * (allocatedHoursByTopic.get(a.topic.id) ?? 0));
          const bMarginal = 1 / (1 + 0.65 * (allocatedHoursByTopic.get(b.topic.id) ?? 0));
          return b.priority.Q * bBoost * bMarginal - a.priority.Q * aBoost * aMarginal;
        });

      const fallback =
        candidates.length > 0
          ? candidates[0]
          : needs.find((n) => (remainingMap.get(n.topic.id) ?? 0) > 0.15 && day < n.examDay);

      if (!fallback) break;

      const rem = remainingMap.get(fallback.topic.id) ?? 0;
      const usedHours = allocMin / 60;
      remainingMap.set(fallback.topic.id, Math.max(0, rem - usedHours));
      allocatedHoursByTopic.set(
        fallback.topic.id,
        (allocatedHoursByTopic.get(fallback.topic.id) ?? 0) + usedHours
      );

      if (!topicFirstScheduledDay.has(fallback.topic.id)) {
        topicFirstScheduledDay.set(fallback.topic.id, day);
      }

      // Decide activity type for this specific slot
      let activityType: ActivityType = fallback.priority.recommendedActivity;
      if (fallback.examDay - day <= 1) {
        activityType = 'mock_assessment';
      } else if (rem <= 1.0 && fallback.priority.effectiveMastery > 0.5) {
        activityType = 'spaced_revision';
      }

      const startHourFormatted = `${String(currentHour).padStart(2, '0')}:00`;
      const endMinTotal = currentHour * 60 + allocMin;
      const endHourFormatted = `${String(Math.floor(endMinTotal / 60)).padStart(2, '0')}:${String(
        endMinTotal % 60
      ).padStart(2, '0')}`;

      newSessions.push({
        id: `sess-v${planVersion}-${day}-${sessionCounter++}`,
        dayOffset: day,
        slotLabel: `${startHourFormatted} – ${endHourFormatted}`,
        startHour: currentHour,
        durationMinutes: allocMin,
        topicId: fallback.topic.id,
        subjectId: fallback.topic.subjectId,
        activityType,
        status: 'scheduled',
        frozen: preferences.freezeNext24Hours && day === 0,
        linkedResourceRef: getResourceRef(fallback.topic.id),
        reason: priorityMap.get(fallback.topic.id)?.explanation ?? 'High weighted priority.',
        priorityScoreAtScheduling: fallback.priority.Q,
      });

      availableMin -= allocMin;
      currentHour += Math.ceil(allocMin / 60);
    }
  }

  // Shortfall analysis
  let unallocatedHours = 0;
  const droppedOrDeferredTopicIds: string[] = [];
  for (const [topicId, rem] of remainingMap.entries()) {
    if (rem > 0.25) {
      unallocatedHours += rem;
      droppedOrDeferredTopicIds.push(topicId);
    }
  }

  const usableCapacityHours = Number(((usableMinutesPerDay * HORIZON_DAYS) / 60).toFixed(1));
  const bufferHoursReserved = Number(((bufferMinutesPerDay * HORIZON_DAYS) / 60).toFixed(1));

  newSessions.sort((a, b) => a.dayOffset - b.dayOffset || a.startHour - b.startHour);

  return {
    version: planVersion,
    generatedAt: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    sessions: newSessions,
    totalRequiredHours: Number(totalRequiredHours.toFixed(1)),
    usableCapacityHours,
    bufferHoursReserved,
    shortfallHours: Number(unallocatedHours.toFixed(1)),
    droppedOrDeferredTopicIds,
    replanSummary: replanReason,
  };
}
