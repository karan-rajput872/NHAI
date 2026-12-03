export type ProjectStatus =
  | 'draft'
  | 'ingesting'
  | 'under_review'
  | 'approved'
  | 'conditionally_approved'
  | 'returned_for_revision';

export type ProjectMode = 'EPC' | 'HAM' | 'BOT';

export interface CreateProjectRequest {
  name: string;
  nh_number: string;
  state: string;
  corridor_length_km: number;
  project_mode: ProjectMode;
  consultant_name: string;
}

export interface ProjectSummary {
  project_id: string;
  name: string;
  nh_number: string;
  state: string;
  corridor_length_km: number;
  project_mode: ProjectMode;
  consultant_name: string;
  status: ProjectStatus;
  document_count: number;
  compliance_score: number | null;
  created_at: string;
  updated_at: string;
}

export interface DPRProject extends ProjectSummary {
  processed_pages_count: number;
  pending_findings_count: number;
  appraisal_remarks?: string | null;
}

export const PROJECT_STATUS_LABELS: Record<ProjectStatus, string> = {
  draft: 'Draft',
  ingesting: 'Ingesting',
  under_review: 'Under Review',
  approved: 'Approved',
  conditionally_approved: 'Conditionally Approved',
  returned_for_revision: 'Returned for Revision',
};
