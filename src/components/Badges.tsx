import React from 'react';
import { ActivityType, CoverageStatus, ProvenanceType } from '../types/cognition';

export const ActivityBadge: React.FC<{ type: ActivityType }> = ({ type }) => {
  const styles: Record<ActivityType, { label: string; cls: string }> = {
    concept_study: {
      label: 'Concept Study',
      cls: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    },
    application_practice: {
      label: 'Application Practice',
      cls: 'bg-amber-50 text-amber-800 border-amber-200',
    },
    spaced_revision: {
      label: 'Spaced Revision',
      cls: 'bg-teal-50 text-teal-800 border-teal-200',
    },
    mock_assessment: {
      label: 'Pre-Exam Mock',
      cls: 'bg-rose-50 text-rose-700 border-rose-200',
    },
  };
  const { label, cls } = styles[type];
  return (
    <span className={`inline-flex items-center px-2 py-0.5 text-xs font-medium rounded-md border ${cls}`}>
      {label}
    </span>
  );
};

export const EvidenceBadge: React.FC<{ level: 'High' | 'Moderate' | 'Limited' }> = ({ level }) => {
  const styles = {
    High: 'bg-teal-50 text-teal-800 border-teal-200',
    Moderate: 'bg-slate-100 text-slate-700 border-slate-200',
    Limited: 'bg-amber-50 text-amber-800 border-amber-200',
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 text-[11px] font-medium rounded border ${styles[level]}`}>
      {level} Evidence
    </span>
  );
};

export const CoverageBadge: React.FC<{ status: CoverageStatus }> = ({ status }) => {
  const map = {
    covered: { label: 'Covered by PDFs', cls: 'bg-teal-50 text-teal-800 border-teal-200' },
    partial: { label: 'Partial Coverage', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
    missing: { label: 'Missing Material', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  };
  const { label, cls } = map[status];
  return (
    <span className={`inline-flex items-center px-2 py-0.5 text-[11px] font-medium rounded border ${cls}`}>
      {label}
    </span>
  );
};

export const ProvenanceBadge: React.FC<{ provenance: ProvenanceType }> = ({ provenance }) => {
  const map = {
    uploaded_source: { label: 'Uploaded Source', cls: 'bg-teal-50 text-teal-800 border-teal-200' },
    external_reference: { label: 'External Reference', cls: 'bg-slate-100 text-slate-700 border-slate-200' },
    ai_explanation: { label: 'AI Explanation (Verify)', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  };
  const { label, cls } = map[provenance];
  return (
    <span className={`inline-flex items-center px-2 py-0.5 text-[11px] font-medium rounded border ${cls}`}>
      {label}
    </span>
  );
};
