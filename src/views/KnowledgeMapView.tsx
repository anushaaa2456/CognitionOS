import React, { useMemo, useState } from 'react';
import { ArrowRight, GitBranch, Lock, Target } from 'lucide-react';
import { CoverageBadge } from '../components/Badges';
import { useCognition } from '../state/CognitionContext';

export const KnowledgeMapView: React.FC = () => {
  const {
    subjects,
    topics,
    priorities,
    learnerStates,
    selectedSubjectId,
    setSelectedSubjectId,
    launchTopicPractice,
  } = useCognition();

  const subjectTopics = topics.filter((t) => t.subjectId === selectedSubjectId);
  const [selectedNodeId, setSelectedNodeId] = useState<string>(subjectTopics[0]?.id ?? '');

  const activeSubject = subjects.find((s) => s.id === selectedSubjectId) ?? subjects[0];
  const stateMap = new Map(learnerStates.map((s) => [s.topicId, s]));
  const priorityMap = new Map(priorities.map((p) => [p.topicId, p]));
  const topicMap = new Map(topics.map((t) => [t.id, t]));

  // Simple topological depth assignment for clean SVG DAG rendering
  const nodePositions = useMemo(() => {
    const depthMap = new Map<string, number>();
    const getDepth = (id: string, visited = new Set<string>()): number => {
      if (depthMap.has(id)) return depthMap.get(id)!;
      if (visited.has(id)) return 0;
      visited.add(id);
      const t = topicMap.get(id);
      if (!t || t.prerequisiteIds.length === 0) {
        depthMap.set(id, 0);
        return 0;
      }
      const d = 1 + Math.max(...t.prerequisiteIds.map((pid) => getDepth(pid, visited)));
      depthMap.set(id, d);
      return d;
    };

    subjectTopics.forEach((t) => getDepth(t.id));

    const byDepth = new Map<number, string[]>();
    for (const t of subjectTopics) {
      const d = depthMap.get(t.id) ?? 0;
      const arr = byDepth.get(d) ?? [];
      arr.push(t.id);
      byDepth.set(d, arr);
    }

    const pos = new Map<string, { x: number; y: number }>();
    const maxDepth = Math.max(1, ...Array.from(byDepth.keys()));
    for (const [depth, ids] of byDepth.entries()) {
      const x = 110 + (depth / Math.max(1, maxDepth)) * 520;
      ids.forEach((id, idx) => {
        const y = ((idx + 1) / (ids.length + 1)) * 320;
        pos.set(id, { x, y });
      });
    }
    return pos;
  }, [subjectTopics, topicMap]);

  const inspectedTopic =
    subjectTopics.find((t) => t.id === selectedNodeId) ?? subjectTopics[0];
  const inspectedState = inspectedTopic ? stateMap.get(inspectedTopic.id) : undefined;
  const inspectedPriority = inspectedTopic ? priorityMap.get(inspectedTopic.id) : undefined;

  if (!activeSubject) {
    return (
      <div className="bg-white rounded-xl border border-[#E6E3DA] p-8 text-center text-sm text-[#5A6272]">
        Create a subject and syllabus topics in <strong>Subjects, Docs &amp; PYQs</strong> to visualize the prerequisite knowledge map.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Subject Selector */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white rounded-xl border border-[#E6E3DA] p-4">
        <div className="flex flex-wrap items-center gap-2">
          {subjects.map((s) => (
            <button
              key={s.id}
              onClick={() => {
                setSelectedSubjectId(s.id);
                const first = topics.find((t) => t.subjectId === s.id);
                if (first) setSelectedNodeId(first.id);
              }}
              className={`px-3.5 py-2 rounded-lg text-sm font-medium cursor-pointer flex items-center gap-2 ${
                s.id === activeSubject.id
                  ? 'bg-[#171B26] text-white'
                  : 'bg-[#F6F5F1] text-[#3A4150] hover:bg-[#ECE9E0]'
              }`}
            >
              <span className="w-2 h-2 rounded-full" style={{ backgroundColor: s.color }} />
              {s.code} · {s.name}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-4 text-xs text-[#5A6272]">
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-teal-500 inline-block" /> Mastery ≥ 70%
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-amber-500 inline-block" /> 45–69%
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-rose-500 inline-block" /> Gap &lt; 45%
          </span>
        </div>
      </div>

      {/* DAG Canvas + Inspector */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-8 bg-white rounded-xl border border-[#E6E3DA] p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-[#171B26] flex items-center gap-2">
              <GitBranch className="w-4 h-4 text-[#3D5AFE]" />
              Prerequisite & Concept Dependency Graph
            </h2>
            <span className="text-xs text-[#5A6272]">Click any node to inspect readiness</span>
          </div>

          <div className="bg-[#FAF9F5] rounded-xl border border-[#E6E3DA] overflow-x-auto">
            <svg viewBox="0 0 740 340" className="w-full min-w-[560px] h-80">
              <defs>
                <marker
                  id="arrow"
                  viewBox="0 0 10 10"
                  refX="8"
                  refY="5"
                  markerWidth="6"
                  markerHeight="6"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#94A3B8" />
                </marker>
              </defs>

              {/* Prerequisite edges */}
              {subjectTopics.flatMap((t) =>
                t.prerequisiteIds.map((pid) => {
                  const from = nodePositions.get(pid);
                  const to = nodePositions.get(t.id);
                  if (!from || !to) return null;
                  return (
                    <line
                      key={`${pid}->${t.id}`}
                      x1={from.x + 68}
                      y1={from.y}
                      x2={to.x - 74}
                      y2={to.y}
                      stroke="#CBD5E1"
                      strokeWidth={2}
                      markerEnd="url(#arrow)"
                    />
                  );
                })
              )}

              {/* Topic Nodes */}
              {subjectTopics.map((t) => {
                const p = nodePositions.get(t.id);
                if (!p) return null;
                const st = stateMap.get(t.id);
                const pr = priorityMap.get(t.id);
                const prof = st?.proficiency ?? 0;
                const ringColor =
                  prof >= 0.7 ? '#0D9488' : prof >= 0.45 ? '#D97706' : '#E11D48';
                const isSelected = t.id === inspectedTopic?.id;

                return (
                  <g
                    key={t.id}
                    transform={`translate(${p.x}, ${p.y})`}
                    onClick={() => setSelectedNodeId(t.id)}
                    className="cursor-pointer"
                  >
                    <rect
                      x={-72}
                      y={-28}
                      width={144}
                      height={56}
                      rx={10}
                      fill={isSelected ? 'var(--node-selected-bg)' : 'var(--bg-surface)'}
                      stroke={isSelected ? '#3D5AFE' : ringColor}
                      strokeWidth={isSelected ? 2.5 : 1.75}
                    />
                    <text
                      x={0}
                      y={-5}
                      textAnchor="middle"
                      fontSize={11}
                      fontWeight={600}
                      fill="var(--text-primary)"
                    >
                      {t.name.length > 21 ? t.name.slice(0, 20) + '…' : t.name}
                    </text>
                    <text
                      x={0}
                      y={14}
                      textAnchor="middle"
                      fontSize={10}
                      fill="var(--text-secondary)"
                      fontFamily="IBM Plex Mono, monospace"
                    >
                      Kᵢ {Math.round(prof * 100)}% · Qᵢ {pr?.Q.toFixed(2) ?? '0.00'}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>
        </div>

        {/* Node Inspector */}
        {inspectedTopic && (
          <div className="lg:col-span-4 bg-white rounded-xl border border-[#E6E3DA] p-5 space-y-4">
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-mono-data text-[#5A6272]">
                  {inspectedTopic.unitName}
                </span>
                <CoverageBadge status={inspectedTopic.coverageStatus} />
              </div>
              <h3 className="text-lg font-semibold text-[#171B26] mt-1">
                {inspectedTopic.name}
              </h3>
              <p className="text-xs text-[#5A6272] mt-1">{inspectedTopic.description}</p>
            </div>

            <div className="grid grid-cols-2 gap-2.5 text-center">
              <div className="p-2.5 rounded-lg bg-[#FAF9F5] border border-[#E6E3DA]">
                <div className="text-[10px] uppercase text-[#5A6272]">Proficiency</div>
                <div className="font-mono-data text-base font-semibold text-[#171B26]">
                  {Math.round((inspectedState?.proficiency ?? 0) * 100)}%
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-[#FAF9F5] border border-[#E6E3DA]">
                <div className="text-[10px] uppercase text-[#5A6272]">Overall Qᵢ</div>
                <div className="font-mono-data text-base font-semibold text-[#3D5AFE]">
                  {inspectedPriority?.Q.toFixed(2) ?? '0.00'}
                </div>
              </div>
            </div>

            <div className="space-y-2 text-xs">
              <div className="font-semibold text-[#171B26]">Prerequisites:</div>
              {inspectedTopic.prerequisiteIds.length === 0 ? (
                <p className="text-[#5A6272]">Foundational topic — no prerequisites.</p>
              ) : (
                <div className="space-y-1.5">
                  {inspectedTopic.prerequisiteIds.map((pid) => {
                    const pre = topicMap.get(pid);
                    const preProf = stateMap.get(pid)?.proficiency ?? 0;
                    const met = preProf >= 0.55;
                    return (
                      <div
                        key={pid}
                        className={`p-2 rounded-lg border flex items-center justify-between ${
                          met
                            ? 'bg-teal-50 border-teal-200 text-teal-900'
                            : 'bg-rose-50 border-rose-200 text-rose-900'
                        }`}
                      >
                        <span className="flex items-center gap-1.5 font-medium">
                          {!met && <Lock className="w-3 h-3" />}
                          {pre?.name}
                        </span>
                        <span className="font-mono-data">{Math.round(preProf * 100)}%</span>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <button
              onClick={() => launchTopicPractice(inspectedTopic.id)}
              className="w-full py-2.5 rounded-lg bg-[#3D5AFE] hover:bg-[#3048D9] text-white text-xs font-medium inline-flex items-center justify-center gap-2 cursor-pointer"
            >
              <Target className="w-3.5 h-3.5" />
              Practice in Assessment Lab <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
};
