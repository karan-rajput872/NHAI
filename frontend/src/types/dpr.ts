/**
 * DPR SENTRY domain contracts derived from INTEGRATION_GAP_REPORT.md.
 *
 * NOTE: Endpoints outside `/health` and `/documents/process` are marked as
 * pending backend implementation until delivered by the backend team.
 */

export type {
  CreateProjectRequest,
  DPRProject,
  ProjectMode,
  ProjectStatus,
  ProjectSummary,
} from './project';
export { PROJECT_STATUS_LABELS } from './project';

export type DprVolumeType =
  | 'main_report'
  | 'schedule'
  | 'boq'
  | 'drawing'
  | 'survey_investigation'
  | 'annexure';

export type JobStage =
  | 'queued'
  | 'validating'
  | 'extracting_text'
  | 'running_ocr'
  | 'extracting_tables'
  | 'extracting_entities'
  | 'validating_rules'
  | 'completed'
  | 'failed';

export type ValidationSeverity = 'critical' | 'high' | 'medium' | 'low';

export type FindingReviewStatus =
  | 'open'
  | 'confirmed'
  | 'dismissed'
  | 'resolved'
  | 'flagged_for_consultant';

export type ProjectAppraisalDecision =
  | 'pending'
  | 'approved'
  | 'conditionally_approved'
  | 'returned_for_revision';

export type ReportFormat = 'json' | 'pdf' | 'docx' | 'xlsx';

export interface BackendConfig {
  max_upload_size_mb: number;
  supported_extensions: string[];
  enabled_rule_packs: string[];
}

export interface DocumentSummary {
  document_id: string;
  project_id: string;
  document_name: string;
  volume_type: DprVolumeType;
  file_size_bytes: number;
  page_count: number;
  scanned_pages_count: number;
  table_count: number;
  status: JobStage;
  processed_at: string;
}

export interface IngestionJob {
  job_id: string;
  document_id: string;
  stage: JobStage;
  progress_pct: number;
  pages_processed: number;
  total_pages: number;
  error_detail: string | null;
}

export interface EvidenceRef {
  evidence_id: string;
  document_id: string;
  document_name: string;
  page_number: number;
  region_type: 'text' | 'table' | 'drawing';
  table_id?: string | null;
  row_index?: number | null;
  bbox?: [number, number, number, number] | null;
  snippet: string;
}

export interface ExtractedFieldValue<T = string | number | null> {
  label: string;
  value: T;
  unit?: string;
  confidence: number | null;
  evidence: EvidenceRef[];
}

export interface BoqLineItem {
  item_no: string;
  description: string;
  unit: string;
  quantity: number;
  unit_rate: number;
  stated_amount: number;
  computed_amount: number;
  has_arithmetic_mismatch: boolean;
  evidence: EvidenceRef[];
}

export interface ExtractionResult {
  project_id: string;
  project_overview: Record<string, ExtractedFieldValue>;
  chainages: Record<string, ExtractedFieldValue>;
  road_geometry: Record<string, ExtractedFieldValue>;
  pavement_design: Record<string, ExtractedFieldValue>;
  structures: Array<Record<string, ExtractedFieldValue>>;
  traffic: Record<string, ExtractedFieldValue>;
  boq_items: BoqLineItem[];
}

export interface ValidationFinding {
  finding_id: string;
  rule_code: string;
  title: string;
  category:
    | 'completeness'
    | 'cross_document'
    | 'boq_arithmetic'
    | 'schedule_integrity'
    | 'irc_morth_compliance'
    | string;
  severity: ValidationSeverity;
  observation: string;
  expected_value: string | null;
  actual_value: string | null;
  review_status: FindingReviewStatus;
  evidence: EvidenceRef[];
}

export interface FindingsSummary {
  total: number;
  critical: number;
  high: number;
  medium: number;
  low: number;
  compliance_score: number | null;
}

export interface FindingsResponse {
  summary: FindingsSummary;
  findings: ValidationFinding[];
}

export interface ReviewFindingPayload {
  action: 'confirm' | 'dismiss' | 'resolve' | 'flag_for_consultant';
  remark: string;
  reviewer_name?: string;
}

export interface ProjectDecisionPayload {
  decision: Exclude<ProjectAppraisalDecision, 'pending'>;
  remarks: string;
}
