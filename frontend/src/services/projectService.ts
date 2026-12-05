import {
  API_BASE_URL,
  ApiHttpError,
  PendingBackendEndpointError,
  buildAuthHeaders,
  clearAuthToken,
  parseErrorResponse,
} from './api';
import type {
  CreateProjectRequest,
  DPRProject,
  ProjectSummary,
} from '../types/project';

export const PROJECTS_API_AVAILABLE =
  import.meta.env.VITE_ENABLE_PROJECTS_API !== 'false';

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

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: buildAuthHeaders(options.headers),
  });
  if (!response.ok) {
    if (response.status === 401) {
      clearAuthToken();
    }
    if (
      response.status === 404 ||
      response.status === 405 ||
      response.status === 501
    ) {
      throw new PendingBackendEndpointError(path, response.status);
    }
    throw new ApiHttpError(
      await parseErrorResponse(response, fallbackError),
      response.status,
    );
  }

  return response.json() as Promise<T>;
}

/**
 * List DPR projects (GET /api/v1/projects).
 * Does not issue HTTP requests until PROJECTS_API_AVAILABLE is true.
 */
export async function listProjects(
  signal?: AbortSignal,
): Promise<ProjectSummary[]> {
  return projectRequestJson<ProjectSummary[]>(
    '/projects',
    { signal },
    'Failed to load DPR projects',
  );
}

/**
 * Fetch a single DPR project workspace (GET /api/v1/projects/{project_id}).
 * Does not issue HTTP requests until PROJECTS_API_AVAILABLE is true.
 */
export async function getProjectById(
  projectId: string,
  signal?: AbortSignal,
): Promise<DPRProject> {
  return projectRequestJson<DPRProject>(
    `/projects/${encodeURIComponent(projectId)}`,
    { signal },
    'Failed to load project details',
  );
}

/**
 * Create a new DPR project (POST /api/v1/projects).
 * Does not issue HTTP requests or simulate creation until PROJECTS_API_AVAILABLE is true.
 */
export async function createProject(
  payload: CreateProjectRequest,
  signal?: AbortSignal,
): Promise<DPRProject> {
  return projectRequestJson<DPRProject>(
    '/projects',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    },
    'Failed to create DPR project',
  );
}
