import { PendingBackendEndpointError, requestJson } from './api';
import type {
  CreateProjectRequest,
  DPRProject,
  ProjectMode,
  ProjectStatus,
  ProjectSummary,
} from '../types/project';

export const PROJECTS_API_AVAILABLE =
  import.meta.env.VITE_ENABLE_PROJECTS_API !== 'false';

interface BackendProjectResponse {
  id: string;
  owner_user_id?: string | null;
  name: string;
  description?: string | null;
  location?: string | null;
  highway_number?: string | null;
  project_metadata?: Record<string, unknown> | null;
  document_count?: number;
  created_at: string;
  updated_at: string;
}

interface BackendProjectListResponse {
  items: BackendProjectResponse[];
  total_records: number;
  page?: number;
  page_size?: number;
  total_pages?: number;
}

function mapProjectSummary(p: BackendProjectResponse): ProjectSummary {
  const meta = (p.project_metadata ?? {}) as Record<string, unknown>;
  const rawStatus = typeof meta.status === 'string' ? meta.status : null;
  const status = (rawStatus ??
    ((p.document_count ?? 0) > 0 ? 'ingesting' : 'draft')) as ProjectStatus;
  const rawMode = typeof meta.project_mode === 'string' ? meta.project_mode : 'EPC';
  const projectMode = (
    rawMode === 'EPC' || rawMode === 'HAM' || rawMode === 'BOT' ? rawMode : 'EPC'
  ) as ProjectMode;

  return {
    project_id: p.id,
    name: p.name,
    nh_number: p.highway_number || '—',
    state: p.location || '—',
    corridor_length_km:
      typeof meta.corridor_length_km === 'number' ? meta.corridor_length_km : 0,
    project_mode: projectMode,
    consultant_name:
      typeof meta.consultant_name === 'string' && meta.consultant_name
        ? meta.consultant_name
        : '—',
    status,
    document_count: p.document_count ?? 0,
    compliance_score:
      typeof meta.compliance_score === 'number' ? meta.compliance_score : null,
    created_at: p.created_at,
    updated_at: p.updated_at,
  };
}

function mapProjectDetail(p: BackendProjectResponse): DPRProject {
  const summary = mapProjectSummary(p);
  return {
    ...summary,
    processed_pages_count: 0,
    pending_findings_count: 0,
    appraisal_remarks: p.description ?? null,
  };
}

function assertProjectsEndpointAvailable(endpoint: string): void {
  if (!PROJECTS_API_AVAILABLE) {
    throw new PendingBackendEndpointError(endpoint, 501);
  }
}

async function projectRequestJson<T>(
  path: string,
  options: RequestInit = {},
  fallbackError = 'Project API request failed',
): Promise<T> {
  assertProjectsEndpointAvailable(path);
  return requestJson<T>(path, options, fallbackError, true);
}

/**
 * List DPR projects (GET /api/v1/projects -> ProjectListResponse).
 */
export async function listProjects(
  signal?: AbortSignal,
): Promise<ProjectSummary[]> {
  const data = await projectRequestJson<BackendProjectListResponse>(
    '/projects',
    { signal },
    'Failed to load DPR projects',
  );
  return (data.items ?? []).map(mapProjectSummary);
}

/**
 * Fetch a single DPR project workspace (GET /api/v1/projects/{project_id}).
 */
export async function getProjectById(
  projectId: string,
  signal?: AbortSignal,
): Promise<DPRProject> {
  const data = await projectRequestJson<BackendProjectResponse>(
    `/projects/${encodeURIComponent(projectId)}`,
    { signal },
    'Failed to load project details',
  );
  return mapProjectDetail(data);
}

/**
 * Create a new DPR project (POST /api/v1/projects).
 */
export async function createProject(
  payload: CreateProjectRequest,
  signal?: AbortSignal,
): Promise<DPRProject> {
  const backendPayload = {
    name: payload.name,
    description: null,
    location: payload.state || null,
    highway_number: payload.nh_number || null,
    project_metadata: {
      consultant_name: payload.consultant_name || null,
      corridor_length_km: payload.corridor_length_km,
      project_mode: payload.project_mode,
      status: 'draft',
    },
  };
  const data = await projectRequestJson<BackendProjectResponse>(
    '/projects',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(backendPayload),
      signal,
    },
    'Failed to create DPR project',
  );
  return mapProjectDetail(data);
}
