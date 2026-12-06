import React, { useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  Check,
  FileText,
  FileUp,
  HelpCircle,
  Plus,
  Sparkles,
  Upload,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CoverageBadge, EvidenceBadge, ProvenanceBadge } from '../components/Badges';
import { DocumentPagesResponse, apiFetchDocumentPages } from '../api/client';
import { useCognition } from '../state/CognitionContext';

export const SubjectsDocsPyqView: React.FC = () => {
  const {
    subjects,
    topics,
    documents,
    papers,
    questions,
    priorities,
    selectedSubjectId,
    setSelectedSubjectId,
    confirmDocumentMapping,
    confirmQuestionMapping,
    uploadMockResource,
    launchTopicPractice,
    createSubject,
    createTopic,
    generateTopicStudyAid,
    updatePyqQuestion,
    backendMode,
  } = useCognition();

  const [inspectedDocPages, setInspectedDocPages] = useState<DocumentPagesResponse | null>(null);
  const [editingQuestionId, setEditingQuestionId] = useState<string | null>(null);
  const [editQText, setEditQText] = useState('');
  const [editQMarks, setEditQMarks] = useState(10);

  const [subPanel, setSubPanel] = useState<'syllabus' | 'resources' | 'pyq'>('syllabus');
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [newFileName, setNewFileName] = useState('Unit5_Z_Transform_Lectures.pdf');
  const [newFileType, setNewFileType] = useState<'PDF' | 'PPTX' | 'Scanned Notes'>('PDF');
  const [newIsPyq, setNewIsPyq] = useState(false);
  const [newYear, setNewYear] = useState(2025);
  const [newTopicId, setNewTopicId] = useState('');
  const [selectedFileObj, setSelectedFileObj] = useState<File | null>(null);

  // Subject Creation Modal State
  const [subjectModalOpen, setSubjectModalOpen] = useState(false);
  const [subjCode, setSubjCode] = useState('CS-401');
  const [subjName, setSubjName] = useState('');
  const [subjSemester, setSubjSemester] = useState('Sem V');
  const [subjCredits, setSubjCredits] = useState(4);
  const [subjColor, setSubjColor] = useState('#3D5AFE');
  const [subjDesc, setSubjDesc] = useState('');

  // Topic Creation Modal State
  const [topicModalOpen, setTopicModalOpen] = useState(false);
  const [topicUnit, setTopicUnit] = useState('Unit 1');
  const [topicName, setTopicName] = useState('');
  const [topicDesc, setTopicDesc] = useState('');
  const [topicHours, setTopicHours] = useState(3.0);
  const [topicDifficulty, setTopicDifficulty] = useState<1 | 2 | 3 | 4 | 5>(3);
  const [topicRelevance, setTopicRelevance] = useState(0.9);
  const [topicInitProf, setTopicInitProf] = useState(30);
  const [topicPrereqs, setTopicPrereqs] = useState<string[]>([]);

  const activeSubject = subjects.find((s) => s.id === selectedSubjectId) ?? subjects[0];
  const subjectTopics = activeSubject
    ? topics.filter((t) => t.subjectId === activeSubject.id)
    : [];
  const subjectDocs = activeSubject
    ? documents.filter((d) => d.subjectId === activeSubject.id)
    : [];
  const subjectPapers = activeSubject
    ? papers.filter((p) => p.subjectId === activeSubject.id)
    : [];
  const subjectQuestions = activeSubject
    ? questions.filter((q) => q.subjectId === activeSubject.id && q.sourceType === 'pyq')
    : [];
  const subjectPriorities = priorities.filter((p) =>
    subjectTopics.some((t) => t.id === p.topicId)
  );

  const priorityMap = new Map(subjectPriorities.map((p) => [p.topicId, p]));
  const topicMap = new Map(topics.map((t) => [t.id, t]));
  const paperMap = new Map(papers.map((p) => [p.id, p]));

  // Uncertain mappings across docs + PYQs in this subject
  const uncertainDocMappings = subjectDocs.flatMap((doc) =>
    doc.topicMappings
      .filter((m) => !m.userVerified && m.confidence < 0.78)
      .map((m) => ({ doc, mapping: m }))
  );
  const uncertainQuestionMappings = subjectQuestions.flatMap((q) =>
    q.topicMappings
      .filter((m) => !m.userVerified && m.confidence < 0.78)
      .map((m) => ({ question: q, mapping: m }))
  );
  const totalUncertain = uncertainDocMappings.length + uncertainQuestionMappings.length;

  // Chart data for PYQ Analytics
  const pyqChartData = subjectTopics.map((t) => {
    const p = priorityMap.get(t.id);
    return {
      name: t.name.length > 18 ? t.name.slice(0, 17) + '…' : t.name,
      fullName: t.name,
      marksShare: p?.historicalMarksShare ?? 0,
      pyqScore: Number(((p?.P ?? 0) * 100).toFixed(0)),
      papers: p?.papersAppearingIn ?? 0,
    };
  });

  const handleCreateSubjectSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!subjName.trim()) return;
    await createSubject({
      code: subjCode.trim() || 'SUBJ-101',
      name: subjName.trim(),
      semester: subjSemester.trim() || 'Sem V',
      credits: subjCredits,
      color: subjColor,
      description: subjDesc.trim(),
    });
    setSubjName('');
    setSubjDesc('');
    setSubjectModalOpen(false);
  };

  const handleCreateTopicSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeSubject || !topicName.trim()) return;
    await createTopic({
      subjectId: activeSubject.id,
      unitName: topicUnit.trim() || 'Unit 1',
      name: topicName.trim(),
      description: topicDesc.trim(),
      estimatedDifficulty: topicDifficulty,
      estimatedHours: topicHours,
      syllabusRelevance: topicRelevance,
      prerequisiteIds: topicPrereqs,
      initialProficiency: topicInitProf / 100,
    });
    setTopicName('');
    setTopicDesc('');
    setTopicPrereqs([]);
    setTopicModalOpen(false);
  };

  const handleUploadSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeSubject) return;
    const fallbackTopic = newTopicId || subjectTopics[subjectTopics.length - 1]?.id || '';
    if (!fallbackTopic || !newFileName.trim()) return;
    uploadMockResource({
      subjectId: activeSubject.id,
      fileName: selectedFileObj?.name ?? newFileName.trim(),
      fileType: newFileType,
      topicId: fallbackTopic,
      isPyq: newIsPyq,
      year: newYear,
      fileObj: selectedFileObj,
    });
    setSelectedFileObj(null);
    setUploadModalOpen(false);
  };

  return (
    <div className="space-y-5">
      {/* Subject Selector + Create Subject + Upload Action */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white rounded-xl border border-[#E6E3DA] p-4">
        <div className="flex flex-wrap items-center gap-2">
          {subjects.map((s) => {
            const active = s.id === activeSubject?.id;
            return (
              <button
                key={s.id}
                onClick={() => setSelectedSubjectId(s.id)}
                className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-colors cursor-pointer flex items-center gap-2 ${
                  active
                    ? 'bg-[#171B26] text-white'
                    : 'bg-[#F6F5F1] text-[#3A4150] hover:bg-[#ECE9E0]'
                }`}
              >
                <span className="w-2 h-2 rounded-full" style={{ backgroundColor: s.color }} />
                <span>{s.code}</span>
                <span className="hidden sm:inline font-normal opacity-80">· {s.name}</span>
              </button>
            );
          })}
          <button
            onClick={() => setSubjectModalOpen(true)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-dashed border-[#C9C4B6] hover:border-[#3D5AFE] text-xs font-medium text-[#3A4150] hover:text-[#3D5AFE] cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" /> New Subject
          </button>
        </div>

        {activeSubject && (
          <button
            onClick={() => {
              const missingTopic = subjectTopics.find((t) => t.coverageStatus !== 'covered');
              setNewTopicId(missingTopic?.id ?? subjectTopics[0]?.id ?? '');
              setUploadModalOpen(true);
            }}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-[#3D5AFE] hover:bg-[#3048D9] text-white text-sm font-medium cursor-pointer shrink-0"
          >
            <Upload className="w-4 h-4" />
            Upload PDF / PYQ
          </button>
        )}
      </div>

      {!activeSubject ? (
        <div className="bg-white rounded-xl border border-[#E6E3DA] p-8 text-center space-y-3">
          <h3 className="text-base font-semibold text-[#171B26]">No subjects added yet</h3>
          <p className="text-xs text-[#5A6272] max-w-md mx-auto">
            Create your first subject to organize its syllabus units, upload PDFs and previous-year question papers, and build a personalised timetable.
          </p>
          <button
            onClick={() => setSubjectModalOpen(true)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#3D5AFE] text-white text-xs font-medium cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" /> Create First Subject
          </button>
        </div>
      ) : (
        <>

      {/* Sub-navigation tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E6E3DA] pb-2">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setSubPanel('syllabus')}
            className={`px-3 py-1.5 rounded-lg text-sm font-medium cursor-pointer ${
              subPanel === 'syllabus'
                ? 'bg-indigo-50 text-[#3D5AFE] border border-indigo-200'
                : 'text-[#5A6272] hover:text-[#171B26]'
            }`}
          >
            Syllabus & Source-Grounded Notes ({subjectTopics.length})
          </button>
          <button
            onClick={() => setSubPanel('resources')}
            className={`px-3 py-1.5 rounded-lg text-sm font-medium cursor-pointer flex items-center gap-1.5 ${
              subPanel === 'resources'
                ? 'bg-indigo-50 text-[#3D5AFE] border border-indigo-200'
                : 'text-[#5A6272] hover:text-[#171B26]'
            }`}
          >
            <span>Documents & Mapping Triage ({subjectDocs.length})</span>
            {totalUncertain > 0 && (
              <span className="px-1.5 py-0.2 rounded-full bg-amber-100 text-amber-800 text-[11px] font-mono-data">
                {totalUncertain}
              </span>
            )}
          </button>
          <button
            onClick={() => setSubPanel('pyq')}
            className={`px-3 py-1.5 rounded-lg text-sm font-medium cursor-pointer ${
              subPanel === 'pyq'
                ? 'bg-indigo-50 text-[#3D5AFE] border border-indigo-200'
                : 'text-[#5A6272] hover:text-[#171B26]'
            }`}
          >
            PYQ Intelligence ({subjectPapers.length} papers)
          </button>
        </div>

        <div className="text-xs text-[#5A6272]">
          {activeSubject.credits} Credits · {subjectTopics.filter((t) => t.coverageStatus === 'missing').length}{' '}
          uncovered topics
        </div>
      </div>

      {/* Sub-panel 1: Syllabus & Coverage */}
      {subPanel === 'syllabus' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-[#5A6272]">
              Organize units, prerequisites, and estimated hours for {activeSubject.name}.
            </p>
            <button
              onClick={() => setTopicModalOpen(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#171B26] hover:bg-[#2A3142] text-white text-xs font-medium cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" /> Add Syllabus Topic
            </button>
          </div>
          {subjectTopics.length === 0 && (
            <div className="bg-white rounded-xl border border-[#E6E3DA] p-6 text-center text-xs text-[#5A6272]">
              No syllabus topics in {activeSubject.code} yet. Click <strong>Add Syllabus Topic</strong> above to define your chapters.
            </div>
          )}
          {subjectTopics.map((topic) => {
            const p = priorityMap.get(topic.id);
            const linkedDocs = subjectDocs.filter((d) =>
              d.topicMappings.some((m) => m.topicId === topic.id)
            );
            return (
              <div
                key={topic.id}
                className="bg-white rounded-xl border border-[#E6E3DA] p-5 space-y-3"
              >
                <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-mono-data text-[#5A6272]">{topic.unitName}</span>
                      <CoverageBadge status={topic.coverageStatus} />
                      {p && <EvidenceBadge level={p.evidenceLevel} />}
                    </div>
                    <h3 className="text-base font-semibold text-[#171B26] mt-1">{topic.name}</h3>
                    <p className="text-sm text-[#5A6272] mt-0.5">{topic.description}</p>
                  </div>

                  <div className="flex items-center gap-3 shrink-0">
                    <div className="text-right">
                      <div className="font-mono-data text-sm font-semibold text-[#171B26]">
                        Qᵢ = {p?.Q.toFixed(2) ?? '0.00'}
                      </div>
                      <div className="text-[11px] text-[#5A6272]">
                        Est. {topic.estimatedHours}h · Diff {topic.estimatedDifficulty}/5
                      </div>
                    </div>
                    <button
                      onClick={() => void generateTopicStudyAid(topic.id)}
                      className="px-3 py-1.5 rounded-lg bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 text-xs font-medium text-[#3D5AFE] cursor-pointer"
                    >
                      Generate Notes
                    </button>
                    <button
                      onClick={() => launchTopicPractice(topic.id)}
                      className="px-3 py-1.5 rounded-lg bg-[#F6F5F1] hover:bg-[#ECE9E0] border border-[#E6E3DA] text-xs font-medium text-[#171B26] cursor-pointer"
                    >
                      Quiz Topic
                    </button>
                  </div>
                </div>

                {/* Linked Docs */}
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-[#5A6272] font-medium flex items-center gap-1">
                    <FileText className="w-3.5 h-3.5" /> Mapped Resources:
                  </span>
                  {linkedDocs.length === 0 ? (
                    <span className="text-rose-700 bg-rose-50 border border-rose-200 px-2 py-0.5 rounded">
                      None uploaded — AI fallback note disclosed below
                    </span>
                  ) : (
                    linkedDocs.map((d) => {
                      const m = d.topicMappings.find((x) => x.topicId === topic.id);
                      return (
                        <span
                          key={d.id}
                          className="px-2 py-0.5 rounded bg-[#FAF9F5] border border-[#E6E3DA] font-mono-data text-[11px]"
                        >
                          {d.fileName} ({m?.pageReference})
                        </span>
                      );
                    })
                  )}
                </div>

                {/* Source-grounded summary notes with Provenance */}
                <div className="space-y-2 pt-2 border-t border-[#EFECE5]">
                  {topic.summaryNotes.map((note, i) => (
                    <div
                      key={i}
                      className="p-3 rounded-lg bg-[#FAF9F5] border border-[#E6E3DA] flex flex-col sm:flex-row sm:items-start justify-between gap-2"
                    >
                      <p className="text-xs text-[#171B26] leading-relaxed">{note.text}</p>
                      <div className="flex flex-col sm:items-end gap-1 shrink-0">
                        <ProvenanceBadge provenance={note.provenance} />
                        <span className="text-[10px] font-mono-data text-[#5A6272]">
                          {note.citation}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Sub-panel 2: Documents & Uncertain Mapping Triage */}
      {subPanel === 'resources' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Document List */}
          <div className="lg:col-span-7 bg-white rounded-xl border border-[#E6E3DA] p-5 space-y-4">
            <h3 className="text-sm font-semibold text-[#171B26] flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-[#3D5AFE]" />
              Uploaded Academic Library
            </h3>

            <div className="space-y-3">
              {subjectDocs.map((doc) => {
                const statusBadge =
                  doc.extractionStatus === 'clean_text'
                    ? 'bg-teal-50 text-teal-800 border-teal-200'
                    : doc.extractionStatus === 'partial_ocr'
                    ? 'bg-amber-50 text-amber-800 border-amber-200'
                    : 'bg-rose-50 text-rose-700 border-rose-200';
                return (
                  <div
                    key={doc.id}
                    className="p-3.5 rounded-lg border border-[#E6E3DA] bg-[#FAF9F5] space-y-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-sm font-semibold text-[#171B26]">{doc.fileName}</div>
                        <div className="text-xs text-[#5A6272] font-mono-data">
                          {doc.fileType} · {doc.pageCount} pages · Uploaded {doc.uploadedAt}
                        </div>
                      </div>
                      <span className={`text-[11px] px-2 py-0.5 rounded border font-mono-data ${statusBadge}`}>
                        {doc.extractionQualityPercent}% ({doc.extractionStatus.replace(/_/g, ' ')})
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                      <div className="flex flex-wrap gap-1.5">
                        {doc.topicMappings.map((m) => (
                          <span
                            key={m.topicId}
                            className={`text-xs px-2 py-0.5 rounded border ${
                              m.userVerified
                                ? 'bg-white border-[#E6E3DA] text-[#171B26]'
                                : 'bg-amber-50 border-amber-200 text-amber-800'
                            }`}
                          >
                            {topicMap.get(m.topicId)?.name ?? m.topicId} ({m.pageReference}) ·{' '}
                            {Math.round(m.confidence * 100)}%
                            {!m.userVerified && ' (needs review)'}
                          </span>
                        ))}
                      </div>
                      {backendMode === 'live' && (
                        <button
                          onClick={async () => {
                            try {
                              const res = await apiFetchDocumentPages(doc.id);
                              setInspectedDocPages(res);
                            } catch {
                              // Ignore seeded placeholder docs without extracted DB pages
                            }
                          }}
                          className="text-[11px] font-medium text-[#3D5AFE] hover:underline cursor-pointer"
                        >
                          Inspect OCR / Extracted Pages
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Human-in-the-loop Mapping Review Queue */}
          <div className="lg:col-span-5 bg-white rounded-xl border border-[#E6E3DA] p-5 space-y-4">
            <div>
              <h3 className="text-sm font-semibold text-[#171B26] flex items-center gap-2">
                <HelpCircle className="w-4 h-4 text-amber-600" />
                Uncertain Mapping Triage ({totalUncertain})
              </h3>
              <p className="text-xs text-[#5A6272] mt-0.5">
                Mappings below 78% confidence require student confirmation before being treated as verified evidence.
              </p>
            </div>

            {totalUncertain === 0 ? (
              <div className="p-4 rounded-lg bg-teal-50 border border-teal-200 text-xs text-teal-900">
                All document and PYQ mappings for {activeSubject.code} are verified.
              </div>
            ) : (
              <div className="space-y-3">
                {uncertainDocMappings.map(({ doc, mapping }) => (
                  <div
                    key={`${doc.id}-${mapping.topicId}`}
                    className="p-3 rounded-lg bg-amber-50/50 border border-amber-200 space-y-2"
                  >
                    <div className="flex justify-between text-xs">
                      <span className="font-semibold text-[#171B26]">Document Chunk</span>
                      <span className="font-mono-data text-amber-800">
                        {Math.round(mapping.confidence * 100)}% conf.
                      </span>
                    </div>
                    <p className="text-xs text-[#3A4150]">
                      <span className="font-mono-data">{doc.fileName}</span> ({mapping.pageReference}) →
                      suggested topic:{' '}
                      <span className="font-semibold">{topicMap.get(mapping.topicId)?.name}</span>
                    </p>
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => confirmDocumentMapping(doc.id, mapping.topicId)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-teal-600 hover:bg-teal-700 text-white text-xs font-medium cursor-pointer"
                      >
                        <Check className="w-3.5 h-3.5" /> Confirm Mapping
                      </button>
                      <select
                        aria-label="Reassign document topic"
                        defaultValue=""
                        onChange={(e) => {
                          if (e.target.value) {
                            confirmDocumentMapping(doc.id, mapping.topicId, e.target.value);
                          }
                        }}
                        className="text-xs border border-[#E6E3DA] rounded px-2 py-1 bg-white"
                      >
                        <option value="" disabled>
                          Reassign topic…
                        </option>
                        {subjectTopics.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.name}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                ))}

                {uncertainQuestionMappings.map(({ question, mapping }) => (
                  <div
                    key={`${question.id}-${mapping.topicId}`}
                    className="p-3 rounded-lg bg-amber-50/50 border border-amber-200 space-y-2"
                  >
                    <div className="flex justify-between text-xs">
                      <span className="font-semibold text-[#171B26]">
                        PYQ Question ({paperMap.get(question.paperId ?? '')?.year})
                      </span>
                      <span className="font-mono-data text-amber-800">
                        {Math.round(mapping.confidence * 100)}% conf.
                      </span>
                    </div>
                    <p className="text-xs text-[#3A4150] line-clamp-2">{question.questionText}</p>
                    <p className="text-xs text-[#5A6272]">
                      Suggested: <span className="font-semibold text-[#171B26]">{topicMap.get(mapping.topicId)?.name}</span> ({mapping.marksShare}m)
                    </p>
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => confirmQuestionMapping(question.id, mapping.topicId)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-teal-600 hover:bg-teal-700 text-white text-xs font-medium cursor-pointer"
                      >
                        <Check className="w-3.5 h-3.5" /> Verify
                      </button>
                      <select
                        aria-label="Reassign question topic"
                        defaultValue=""
                        onChange={(e) => {
                          if (e.target.value) {
                            confirmQuestionMapping(question.id, mapping.topicId, e.target.value);
                          }
                        }}
                        className="text-xs border border-[#E6E3DA] rounded px-2 py-1 bg-white"
                      >
                        <option value="" disabled>
                          Reassign…
                        </option>
                        {subjectTopics.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.name}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Sub-panel 3: PYQ Intelligence Analytics */}
      {subPanel === 'pyq' && (
        <div className="space-y-5">
          {/* Epistemic Disclaimer Banner (PRD Section 3.3) */}
          <div className="p-3.5 rounded-xl bg-[#FAF9F5] border border-[#E6E3DA] flex items-start gap-3">
            <AlertCircle className="w-4 h-4 text-[#3D5AFE] shrink-0 mt-0.5" />
            <div className="text-xs text-[#3A4150] leading-relaxed">
              <span className="font-semibold text-[#171B26]">
                Analysed {subjectPapers.length} past papers ({subjectQuestions.length} extracted questions).
              </span>{' '}
              Historical frequency is normalized across paper optional-choice totals and highlights recurring patterns—it does not guarantee future examination questions. Never skip uncovered syllabus topics solely due to low PYQ count.
            </div>
          </div>

          {/* Chart + Table */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-5 bg-white rounded-xl border border-[#E6E3DA] p-5">
              <h3 className="text-sm font-semibold text-[#171B26] mb-1">
                Historical Marks Share (%) vs. PYQ Priority
              </h3>
              <p className="text-xs text-[#5A6272] mb-4">
                Normalized across {subjectPapers.length} papers in {activeSubject.code}
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={pyqChartData} layout="vertical" margin={{ left: 8, right: 16 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" />
                    <XAxis type="number" tick={{ fontSize: 11, fill: 'var(--text-secondary)' }} />
                    <YAxis
                      type="category"
                      dataKey="name"
                      width={125}
                      tick={{ fontSize: 11, fill: 'var(--text-primary)' }}
                    />
                    <Tooltip />
                    <Bar dataKey="marksShare" name="Marks Share (%)" fill={activeSubject.color} radius={[0, 4, 4, 0]} />
                    <Bar dataKey="pyqScore" name="PYQ Score (Pᵢ×100)" fill="#94A3B8" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="lg:col-span-7 bg-white rounded-xl border border-[#E6E3DA] p-5 overflow-x-auto">
              <h3 className="text-sm font-semibold text-[#171B26] mb-3">
                Weighted Topic Priority & PDF Linkage
              </h3>
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#E6E3DA] text-[#5A6272]">
                    <th className="pb-2 font-medium">Topic</th>
                    <th className="pb-2 font-medium text-right">Marks %</th>
                    <th className="pb-2 font-medium text-right">Papers</th>
                    <th className="pb-2 font-medium text-right">Pᵢ</th>
                    <th className="pb-2 font-medium pl-4">Supporting Material</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EFECE5]">
                  {subjectPriorities.map((p) => {
                    const t = topicMap.get(p.topicId);
                    if (!t) return null;
                    const doc = subjectDocs.find((d) =>
                      d.topicMappings.some((m) => m.topicId === t.id)
                    );
                    return (
                      <tr key={t.id}>
                        <td className="py-2.5 font-medium text-[#171B26]">{t.name}</td>
                        <td className="py-2.5 text-right font-mono-data">{p.historicalMarksShare}%</td>
                        <td className="py-2.5 text-right font-mono-data">
                          {p.papersAppearingIn}/{p.totalPapersInSubject}
                        </td>
                        <td className="py-2.5 text-right font-mono-data font-semibold text-[#3D5AFE]">
                          {p.P.toFixed(2)}
                        </td>
                        <td className="py-2.5 pl-4 text-[#5A6272]">
                          {doc ? (
                            <span className="font-mono-data text-[11px]">{doc.fileName}</span>
                          ) : (
                            <span className="text-rose-700 font-medium">Missing PDF</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Extracted PYQ Questions */}
          <div className="bg-white rounded-xl border border-[#E6E3DA] p-5 space-y-3">
            <h3 className="text-sm font-semibold text-[#171B26]">
              Extracted Questions ({subjectQuestions.length})
            </h3>
            <div className="divide-y divide-[#EFECE5]">
              {subjectQuestions.map((q) => {
                const paper = q.paperId ? paperMap.get(q.paperId) : undefined;
                return (
                  <div key={q.id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="font-mono-data font-semibold text-[#171B26]">
                          {paper?.year ?? 'PYQ'}
                        </span>
                        <span className="px-2 py-0.5 rounded bg-[#F6F5F1] border border-[#E6E3DA] font-mono-data">
                          {q.marks} marks
                        </span>
                        <span className="px-2 py-0.5 rounded bg-indigo-50 text-indigo-700">
                          {q.questionFormat}
                        </span>
                        <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 capitalize">
                          {q.cognitiveType}
                        </span>
                        <button
                          onClick={() => {
                            setEditingQuestionId(q.id);
                            setEditQText(q.questionText);
                            setEditQMarks(q.marks);
                          }}
                          className="text-[11px] font-medium text-[#3D5AFE] hover:underline cursor-pointer"
                        >
                          Edit
                        </button>
                      </div>
                      {editingQuestionId === q.id ? (
                        <div className="flex flex-col sm:flex-row gap-2 pt-1">
                          <input
                            value={editQText}
                            onChange={(e) => setEditQText(e.target.value)}
                            className="flex-1 px-2.5 py-1.5 rounded border border-[#E6E3DA] text-xs"
                          />
                          <input
                            type="number"
                            min={1}
                            max={50}
                            value={editQMarks}
                            onChange={(e) => setEditQMarks(Number(e.target.value))}
                            className="w-20 px-2.5 py-1.5 rounded border border-[#E6E3DA] text-xs font-mono-data"
                          />
                          <button
                            onClick={async () => {
                              await updatePyqQuestion(q.id, {
                                questionText: editQText,
                                marks: editQMarks,
                              });
                              setEditingQuestionId(null);
                            }}
                            className="px-3 py-1.5 rounded bg-[#3D5AFE] text-white text-xs font-medium cursor-pointer"
                          >
                            Save
                          </button>
                          <button
                            onClick={() => setEditingQuestionId(null)}
                            className="px-2.5 py-1.5 rounded border border-[#E6E3DA] text-xs cursor-pointer"
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <p className="text-sm text-[#171B26]">{q.questionText}</p>
                      )}
                    </div>

                    <div className="flex flex-wrap gap-1.5 shrink-0">
                      {q.topicMappings.map((m) => (
                        <span
                          key={m.topicId}
                          className={`text-xs px-2 py-1 rounded border ${
                            m.userVerified
                              ? 'bg-teal-50 border-teal-200 text-teal-800'
                              : 'bg-amber-50 border-amber-200 text-amber-800'
                          }`}
                        >
                          {topicMap.get(m.topicId)?.name} ({m.marksShare}m)
                        </span>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Upload Mock Resource Modal */}
      {uploadModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/30 backdrop-blur-xs flex items-center justify-center p-4">
          <form
            onSubmit={handleUploadSubmit}
            className="bg-white rounded-2xl border border-[#E6E3DA] p-6 max-w-md w-full space-y-4 shadow-xl"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-[#171B26] flex items-center gap-2">
                <FileUp className="w-4 h-4 text-[#3D5AFE]" />
                Simulate Resource / PYQ Ingestion
              </h3>
              <button
                type="button"
                onClick={() => setUploadModalOpen(false)}
                className="text-xs text-[#5A6272] hover:text-[#171B26] cursor-pointer"
              >
                Close
              </button>
            </div>

            <div className="space-y-3 text-sm">
              <div>
                <label className="block text-xs font-medium text-[#5A6272] mb-1">
                  Resource Kind
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => setNewIsPyq(false)}
                    className={`py-2 rounded-lg border text-xs font-medium cursor-pointer ${
                      !newIsPyq
                        ? 'bg-indigo-50 border-[#3D5AFE] text-[#3D5AFE]'
                        : 'border-[#E6E3DA] text-[#5A6272]'
                    }`}
                  >
                    Lecture PDF / Notes
                  </button>
                  <button
                    type="button"
                    onClick={() => setNewIsPyq(true)}
                    className={`py-2 rounded-lg border text-xs font-medium cursor-pointer ${
                      newIsPyq
                        ? 'bg-indigo-50 border-[#3D5AFE] text-[#3D5AFE]'
                        : 'border-[#E6E3DA] text-[#5A6272]'
                    }`}
                  >
                    Previous-Year Paper
                  </button>
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-[#5A6272] mb-1">
                  Upload File (.pdf, .pptx, .png/.jpg scan, .txt)
                </label>
                <input
                  type="file"
                  accept=".pdf,.pptx,.txt,.md,.png,.jpg,.jpeg,.webp"
                  onChange={(e) => {
                    const f = e.target.files?.[0] ?? null;
                    setSelectedFileObj(f);
                    if (f) {
                      setNewFileName(f.name);
                      if (/\.(png|jpe?g|webp|bmp|tiff)$/i.test(f.name)) {
                        setNewFileType('Scanned Notes');
                      }
                    }
                  }}
                  className="w-full text-xs text-[#5A6272]"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-[#5A6272] mb-1">File Name</label>
                <input
                  value={newFileName}
                  onChange={(e) => setNewFileName(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
                />
              </div>

              {!newIsPyq ? (
                <div>
                  <label className="block text-xs font-medium text-[#5A6272] mb-1">Format</label>
                  <select
                    value={newFileType}
                    onChange={(e) =>
                      setNewFileType(e.target.value as 'PDF' | 'PPTX' | 'Scanned Notes')
                    }
                    className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm bg-white"
                  >
                    <option value="PDF">PDF (text-based)</option>
                    <option value="PPTX">PowerPoint Slides (PPTX)</option>
                    <option value="Scanned Notes">Scanned Handwritten Notes (OCR)</option>
                  </select>
                </div>
              ) : (
                <div>
                  <label className="block text-xs font-medium text-[#5A6272] mb-1">Exam Year</label>
                  <input
                    type="number"
                    value={newYear}
                    onChange={(e) => setNewYear(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
                  />
                </div>
              )}

              <div>
                <label className="block text-xs font-medium text-[#5A6272] mb-1">
                  Primary Mapped Topic
                </label>
                <select
                  value={newTopicId}
                  onChange={(e) => setNewTopicId(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm bg-white"
                >
                  {subjectTopics.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name} ({t.coverageStatus})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setUploadModalOpen(false)}
                className="px-3.5 py-2 rounded-lg border border-[#E6E3DA] text-xs font-medium cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#3D5AFE] text-white text-xs font-medium cursor-pointer"
              >
                <Sparkles className="w-3.5 h-3.5" />
                Ingest & Recalculate Plan
              </button>
            </div>
          </form>
        </div>
      )}
        </>
      )}

      {/* Create Subject Modal */}
      {subjectModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/30 backdrop-blur-xs flex items-center justify-center p-4">
          <form
            onSubmit={handleCreateSubjectSubmit}
            className="bg-white rounded-2xl border border-[#E6E3DA] p-6 max-w-md w-full space-y-4 shadow-xl"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-[#171B26]">Create New Subject</h3>
              <button
                type="button"
                onClick={() => setSubjectModalOpen(false)}
                className="text-xs text-[#5A6272] hover:text-[#171B26] cursor-pointer"
              >
                Close
              </button>
            </div>
            <div className="space-y-3 text-sm">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-[#5A6272] mb-1">Course Code</label>
                  <input
                    required
                    value={subjCode}
                    onChange={(e) => setSubjCode(e.target.value)}
                    placeholder="e.g. CS-401"
                    className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#5A6272] mb-1">Credits</label>
                  <input
                    type="number"
                    min={1}
                    max={10}
                    value={subjCredits}
                    onChange={(e) => setSubjCredits(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-[#5A6272] mb-1">Subject Name</label>
                <input
                  required
                  value={subjName}
                  onChange={(e) => setSubjName(e.target.value)}
                  placeholder="e.g. Operating Systems"
                  className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-[#5A6272] mb-1">Semester</label>
                  <input
                    value={subjSemester}
                    onChange={(e) => setSubjSemester(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#5A6272] mb-1">Accent Color</label>
                  <div className="flex items-center gap-2 pt-1.5">
                    {['#3D5AFE', '#0D9488', '#D97706', '#7C3AED', '#E11D48'].map((hex) => (
                      <button
                        key={hex}
                        type="button"
                        onClick={() => setSubjColor(hex)}
                        className={`w-6 h-6 rounded-full cursor-pointer border-2 ${
                          subjColor === hex ? 'border-[#171B26]' : 'border-transparent'
                        }`}
                        style={{ backgroundColor: hex }}
                      />
                    ))}
                  </div>
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-[#5A6272] mb-1">Description</label>
                <input
                  value={subjDesc}
                  onChange={(e) => setSubjDesc(e.target.value)}
                  placeholder="Core units and syllabus summary"
                  className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setSubjectModalOpen(false)}
                className="px-3.5 py-2 rounded-lg border border-[#E6E3DA] text-xs font-medium cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-4 py-2 rounded-lg bg-[#3D5AFE] text-white text-xs font-medium cursor-pointer"
              >
                Create Subject
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Create Syllabus Topic Modal */}
      {topicModalOpen && activeSubject && (
        <div className="fixed inset-0 z-50 bg-black/30 backdrop-blur-xs flex items-center justify-center p-4">
          <form
            onSubmit={handleCreateTopicSubmit}
            className="bg-white rounded-2xl border border-[#E6E3DA] p-6 max-w-md w-full space-y-4 shadow-xl max-h-[90vh] overflow-y-auto"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-[#171B26]">
                Add Syllabus Topic ({activeSubject.code})
              </h3>
              <button
                type="button"
                onClick={() => setTopicModalOpen(false)}
                className="text-xs text-[#5A6272] hover:text-[#171B26] cursor-pointer"
              >
                Close
              </button>
            </div>
            <div className="space-y-3 text-sm">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-[#5A6272] mb-1">Unit</label>
                  <input
                    value={topicUnit}
                    onChange={(e) => setTopicUnit(e.target.value)}
                    placeholder="Unit 1"
                    className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#5A6272] mb-1">Est. Hours</label>
                  <input
                    type="number"
                    min={0.5}
                    max={20}
                    step={0.5}
                    value={topicHours}
                    onChange={(e) => setTopicHours(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-[#5A6272] mb-1">Topic Name</label>
                <input
                  required
                  value={topicName}
                  onChange={(e) => setTopicName(e.target.value)}
                  placeholder="e.g. Virtual Memory & Paging"
                  className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#5A6272] mb-1">Description</label>
                <input
                  value={topicDesc}
                  onChange={(e) => setTopicDesc(e.target.value)}
                  placeholder="Key concepts & subtopics"
                  className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-[#5A6272] mb-1">
                    Difficulty ({topicDifficulty}/5)
                  </label>
                  <input
                    type="range"
                    min={1}
                    max={5}
                    value={topicDifficulty}
                    onChange={(e) =>
                      setTopicDifficulty(Number(e.target.value) as 1 | 2 | 3 | 4 | 5)
                    }
                    className="w-full accent-[#3D5AFE]"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#5A6272] mb-1">
                    Syllabus Relevance ({topicRelevance.toFixed(2)})
                  </label>
                  <input
                    type="range"
                    min={0.2}
                    max={1}
                    step={0.05}
                    value={topicRelevance}
                    onChange={(e) => setTopicRelevance(Number(e.target.value))}
                    className="w-full accent-[#3D5AFE]"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-[#5A6272] mb-1">
                  Current Self-Assessed Proficiency ({topicInitProf}%)
                </label>
                <input
                  type="range"
                  min={5}
                  max={90}
                  step={5}
                  value={topicInitProf}
                  onChange={(e) => setTopicInitProf(Number(e.target.value))}
                  className="w-full accent-[#3D5AFE]"
                />
              </div>
              {subjectTopics.length > 0 && (
                <div>
                  <label className="block text-xs font-medium text-[#5A6272] mb-1">
                    Prerequisites (optional)
                  </label>
                  <div className="space-y-1 max-h-28 overflow-y-auto p-2 rounded-lg border border-[#E6E3DA] bg-[#FAF9F5]">
                    {subjectTopics.map((t) => (
                      <label key={t.id} className="flex items-center gap-2 text-xs cursor-pointer">
                        <input
                          type="checkbox"
                          checked={topicPrereqs.includes(t.id)}
                          onChange={(e) =>
                            setTopicPrereqs((prev) =>
                              e.target.checked ? [...prev, t.id] : prev.filter((x) => x !== t.id)
                            )
                          }
                        />
                        <span>{t.name}</span>
                      </label>
                    ))}
                  </div>
                </div>
              )}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setTopicModalOpen(false)}
                className="px-3.5 py-2 rounded-lg border border-[#E6E3DA] text-xs font-medium cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-4 py-2 rounded-lg bg-[#3D5AFE] text-white text-xs font-medium cursor-pointer"
              >
                Add Topic & Replan
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Inspected OCR / Extracted Pages Modal */}
      {inspectedDocPages && (
        <div className="fixed inset-0 z-50 bg-black/30 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-[#E6E3DA] p-6 max-w-2xl w-full space-y-4 shadow-xl max-h-[85vh] flex flex-col">
            <div className="flex items-center justify-between border-b border-[#EFECE5] pb-3">
              <div>
                <h3 className="text-base font-semibold text-[#171B26]">
                  Extracted Pages — {inspectedDocPages.file_name}
                </h3>
                <p className="text-xs text-[#5A6272] font-mono-data">
                  Status: {inspectedDocPages.processing_status} · Quality:{' '}
                  {inspectedDocPages.extraction_quality_percent}%
                </p>
              </div>
              <button
                onClick={() => setInspectedDocPages(null)}
                className="text-xs text-[#5A6272] hover:text-[#171B26] cursor-pointer"
              >
                Close
              </button>
            </div>
            <div className="space-y-3 overflow-y-auto pr-1">
              {inspectedDocPages.pages.map((pg) => (
                <div
                  key={pg.page_number}
                  className="p-3 rounded-lg bg-[#FAF9F5] border border-[#E6E3DA] space-y-1.5"
                >
                  <div className="flex items-center justify-between text-xs font-mono-data text-[#5A6272]">
                    <span>Page {pg.page_number}</span>
                    <span className="px-2 py-0.5 rounded bg-white border border-[#E6E3DA]">
                      {pg.extraction_method}
                    </span>
                  </div>
                  <pre className="text-xs text-[#171B26] whitespace-pre-wrap font-sans leading-relaxed">
                    {pg.extracted_text || '(No text detected on this page)'}
                  </pre>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
