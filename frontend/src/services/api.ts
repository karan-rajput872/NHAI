import type { DocumentProcessResponse, HealthStatus } from '../types/document';
import type {
  BackendConfig,
  DocumentSummary,
  DprVolumeType,
  ExtractionResult,
  FindingsResponse,
  IngestionJob,
  ProjectDecisionPayload,
  ProjectSummary,
  ReportFormat,
  ReviewFindingPayload,
  ValidationFinding,
} from '../types/dpr';

import {
  ApiHttpError,
  classifyHttpErrorKind,
  classifyNetworkOrCorsError,
  detectApiConfigurationError,
  parseErrorResponse,
  parseJsonResponse,
  resolveApiBaseUrl,
} from './apiUtils';
export {
  ApiHttpError,
  classifyApiHealthState,
  classifyHttpErrorKind,
  classifyNetworkOrCorsError,
  detectApiConfigurationError,
  extractApiErrorDetail,
  parseErrorResponse,
  parseJsonResponse,
  resolveApiBaseUrl,
} from './apiUtils';
export type { ApiErrorKind, ApiHealthState } from './apiUtils';

export const API_BASE_URL = resolveApiBaseUrl(
  import.meta.env.VITE_API_BASE_URL,
  import.meta.env.PROD,
);

const AUTH_TOKEN_STORAGE_KEY = 'dpr_access_token';

export function getAuthToken(): string | null {
  try {
    return window.sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setAuthToken(token: string): void {
  try {
    window.sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token);
  } catch {
    // Ignore storage quota / SSR errors.
  }
}

export function clearAuthToken(): void {
  try {
    window.sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage errors.
  }
}

export function buildAuthHeaders(extra?: HeadersInit): Headers {
  const headers = new Headers(extra);
  const token = getAuthToken();
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  return headers;
}

/**
 * Thrown when a planned backend endpoint is not yet implemented (404/405/501).
 */
export class PendingBackendEndpointError extends Error {
  readonly endpoint: string;
  readonly statusCode: number;

  constructor(endpoint: string, statusCode: number) {
    super(
      `Backend endpoint ${endpoint} is not yet available (HTTP ${statusCode}).`,
    );
    this.name = 'PendingBackendEndpointError';
    this.endpoint = endpoint;
    this.statusCode = statusCode;
  }
}

export async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  fallbackError = 'API request failed',
  markMissingAsPending = false,
): Promise<T> {
  const configError = detectApiConfigurationError(
    API_BASE_URL,
    typeof window !== 'undefined' ? window.location.origin : undefined,
  );
  if (configError) {
    throw new ApiHttpError(configError, 0, 'unconfigured');
  }

  const cleanPath = path.startsWith('/') ? path : `/${path}`;
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${cleanPath}`, {
      ...options,
      headers: buildAuthHeaders(options.headers),
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err;
    }
    throw await classifyNetworkOrCorsError(API_BASE_URL);
  }
  if (!response.ok) {
    if (response.status === 401) {
      clearAuthToken();
    }
    if (
      markMissingAsPending &&
      (response.status === 404 ||
        response.status === 405 ||
        response.status === 501)
    ) {
      throw new PendingBackendEndpointError(cleanPath, response.status);
    }
    throw new ApiHttpError(
      await parseErrorResponse(response, fallbackError),
      response.status,
      classifyHttpErrorKind(response.status),
    );
  }
  return parseJsonResponse<T>(response);
}

export async function requestBlob(
  path: string,
  fallbackError = 'File download failed',
  signal?: AbortSignal,
): Promise<Blob> {
  const configError = detectApiConfigurationError(
    API_BASE_URL,
    typeof window !== 'undefined' ? window.location.origin : undefined,
  );
  if (configError) {
    throw new ApiHttpError(configError, 0, 'unconfigured');
  }

  const cleanPath = path.startsWith('/') ? path : `/${path}`;
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${cleanPath}`, {
      method: 'GET',
      headers: buildAuthHeaders(),
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err;
    }
    throw await classifyNetworkOrCorsError(API_BASE_URL);
  }
  if (!response.ok) {
    if (response.status === 401) {
      clearAuthToken();
    }
    throw new ApiHttpError(
      await parseErrorResponse(response, fallbackError),
      response.status,
      classifyHttpErrorKind(response.status),
    );
  }
  return response.blob();
}

// ============================================================================
// LIVE BACKEND ENDPOINTS (Implemented & Verified)
// ============================================================================

export async function fetchHealth(signal?: AbortSignal): Promise<HealthStatus> {
  return requestJson<HealthStatus>(
    '/health',
    { signal },
    'Health check failed',
  );
}

export async function processDocument(
  file: File,
  signal?: AbortSignal,
): Promise<DocumentProcessResponse> {
  const formData = new FormData();
  formData.append('file', file);

  return requestJson<DocumentProcessResponse>(
    '/documents/process',
    {
      method: 'POST',
      body: formData,
      signal,
    },
    'Document processing failed',
  );
}

// ============================================================================
// PENDING BACKEND ENDPOINTS (Contracts from INTEGRATION_GAP_REPORT.md)
// ============================================================================

/** @pendingBackend Requires GET /api/v1/config */
export async function fetchBackendConfig(
  signal?: AbortSignal,
): Promise<BackendConfig> {
  return requestJson<BackendConfig>(
    '/config',
    { signal },
    'Failed to load backend configuration',
    true,
  );
}

// Note: Project endpoints live in src/services/projectService.ts.

/** @pendingBackend Requires POST /api/v1/projects/{projectId}/documents */
export async function uploadProjectDocument(
  projectId: string,
  file: File,
  volumeType: DprVolumeType,
  signal?: AbortSignal,
): Promise<IngestionJob> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('volume_type', volumeType);

  return requestJson<IngestionJob>(
    `/projects/${encodeURIComponent(projectId)}/documents`,
    {
      method: 'POST',
      body: formData,
      signal,
    },
    'Failed to queue DPR volume upload',
    true,
  );
}

/** @pendingBackend Requires GET /api/v1/projects/{projectId}/documents */
export async function fetchProjectDocuments(
  projectId: string,
  signal?: AbortSignal,
): Promise<DocumentSummary[]> {
  return requestJson<DocumentSummary[]>(
    `/projects/${encodeURIComponent(projectId)}/documents`,
    { signal },
    'Failed to load project documents',
    true,
  );
}

/** @pendingBackend Requires GET /api/v1/jobs/{jobId} */
export async function fetchJobStatus(
  jobId: string,
  signal?: AbortSignal,
): Promise<IngestionJob> {
  return requestJson<IngestionJob>(
    `/jobs/${encodeURIComponent(jobId)}`,
    { signal },
    'Failed to fetch ingestion job status',
    true,
  );
}

/** @pendingBackend Requires GET /api/v1/projects/{projectId}/extraction */
export async function fetchProjectExtraction(
  projectId: string,
  signal?: AbortSignal,
): Promise<ExtractionResult> {
  return requestJson<ExtractionResult>(
    `/projects/${encodeURIComponent(projectId)}/extraction`,
    { signal },
    'Failed to fetch extracted engineering data',
    true,
  );
}

/** @pendingBackend Requires POST /api/v1/projects/{projectId}/validate */
export async function triggerProjectValidation(
  projectId: string,
  signal?: AbortSignal,
): Promise<{ job_id: string }> {
  return requestJson<{ job_id: string }>(
    `/projects/${encodeURIComponent(projectId)}/validate`,
    { method: 'POST', signal },
    'Failed to trigger validation run',
    true,
  );
}

/** @pendingBackend Requires GET /api/v1/projects/{projectId}/findings */
export async function fetchProjectFindings(
  projectId: string,
  params?: { severity?: string; category?: string; status?: string },
  signal?: AbortSignal,
): Promise<FindingsResponse> {
  const search = new URLSearchParams();
  if (params?.severity) search.set('severity', params.severity);
  if (params?.category) search.set('category', params.category);
  if (params?.status) search.set('status', params.status);
  const qs = search.toString();
  return requestJson<FindingsResponse>(
    `/projects/${encodeURIComponent(projectId)}/findings${qs ? `?${qs}` : ''}`,
    { signal },
    'Failed to fetch validation findings',
    true,
  );
}

/** @pendingBackend Requires PATCH /api/v1/findings/{findingId}/review */
export async function reviewFinding(
  findingId: string,
  payload: ReviewFindingPayload,
  signal?: AbortSignal,
): Promise<ValidationFinding> {
  return requestJson<ValidationFinding>(
    `/findings/${encodeURIComponent(findingId)}/review`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    },
    'Failed to submit finding review',
    true,
  );
}

/** @pendingBackend Requires POST /api/v1/projects/{projectId}/decision */
export async function submitProjectDecision(
  projectId: string,
  payload: ProjectDecisionPayload,
  signal?: AbortSignal,
): Promise<ProjectSummary> {
  return requestJson<ProjectSummary>(
    `/projects/${encodeURIComponent(projectId)}/decision`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    },
    'Failed to record project decision',
    true,
  );
}

/** @pendingBackend Requires GET /api/v1/documents/{documentId}/file */
export function getDocumentFileUrl(documentId: string): string {
  return `${API_BASE_URL}/documents/${encodeURIComponent(documentId)}/file`;
}

/** @pendingBackend Requires GET /api/v1/projects/{projectId}/reports */
export function getReportDownloadUrl(
  projectId: string,
  format: ReportFormat,
): string {
  return `${API_BASE_URL}/projects/${encodeURIComponent(projectId)}/reports?format=${encodeURIComponent(format)}`;
}
