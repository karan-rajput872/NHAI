import type { PageText } from './document';
import type { DprVolumeType } from './dpr';

export type DocumentLifecycleStatus =
  | 'uploaded'
  | 'queued'
  | 'uploading'
  | 'processing'
  | 'completed'
  | 'failed';

export type BackendProcessingStageId =
  | 'upload_received'
  | 'pdf_inspection'
  | 'text_extraction'
  | 'ocr_processing'
  | 'table_extraction'
  | 'structured_extraction'
  | 'processing_completed'
  | 'processing_failed';

export interface DocumentCategoryMeta {
  id: DprVolumeType;
  label: string;
  shortLabel: string;
  badgeClasses: string;
}

export const DOCUMENT_CATEGORIES: DocumentCategoryMeta[] = [
  {
    id: 'main_report',
    label: 'Main DPR Report',
    shortLabel: 'Main DPR',
    badgeClasses: 'border-blue-200 bg-blue-50 text-blue-800',
  },
  {
    id: 'schedule',
    label: 'Technical Schedules',
    shortLabel: 'Schedules',
    badgeClasses: 'border-indigo-200 bg-indigo-50 text-indigo-800',
  },
  {
    id: 'boq',
    label: 'BOQ & Cost Estimates',
    shortLabel: 'BOQ & Cost',
    badgeClasses: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  },
  {
    id: 'drawing',
    label: 'Drawings & GAD',
    shortLabel: 'Drawings',
    badgeClasses: 'border-amber-200 bg-amber-50 text-amber-800',
  },
  {
    id: 'survey_investigation',
    label: 'Survey & Investigation Reports',
    shortLabel: 'Surveys',
    badgeClasses: 'border-cyan-200 bg-cyan-50 text-cyan-800',
  },
  {
    id: 'annexure',
    label: 'Supporting Documents / Annexures',
    shortLabel: 'Annexures',
    badgeClasses: 'border-slate-300 bg-slate-100 text-slate-700',
  },
];

export const DOCUMENT_CATEGORY_MAP: Record<
  DprVolumeType,
  DocumentCategoryMeta
> = DOCUMENT_CATEGORIES.reduce(
  (acc, item) => {
    acc[item.id] = item;
    return acc;
  },
  {} as Record<DprVolumeType, DocumentCategoryMeta>,
);

export const PROCESSING_STAGE_LABELS: Array<{
  id: BackendProcessingStageId;
  label: string;
}> = [
  { id: 'upload_received', label: 'Upload received' },
  { id: 'pdf_inspection', label: 'PDF inspection' },
  { id: 'text_extraction', label: 'Text extraction' },
  { id: 'ocr_processing', label: 'OCR processing' },
  { id: 'table_extraction', label: 'Table extraction' },
  { id: 'structured_extraction', label: 'Structured extraction' },
  { id: 'processing_completed', label: 'Processing completed' },
  { id: 'processing_failed', label: 'Processing failed' },
];

export interface ManagedDocument {
  id: string;
  projectId: string;
  documentName: string;
  category: DprVolumeType;
  fileType: string;
  fileSizeBytes: number;
  pageCount: number | null;
  totalCharacters: number | null;
  uploadedAt: string;
  processedAt: string | null;
  status: DocumentLifecycleStatus;
  uploadProgressPct: number | null;
  processingStage: BackendProcessingStageId | null;
  processingMessage: string | null;
  errorMessage: string | null;
  source: 'session_sync_api' | 'project_async_api';
  pages?: PageText[];
}

export interface QueuedUploadFile {
  localId: string;
  file: File;
  category: DprVolumeType;
  validationError: string | null;
  status: DocumentLifecycleStatus;
  uploadProgressPct: number;
  errorMessage: string | null;
}
