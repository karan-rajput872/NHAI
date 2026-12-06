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
  extractApiErrorDetail,
  looksLikeHtmlPayload,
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

const env = (import.meta as ImportMeta & { env?: Record<string, string | boolean | undefined> }).env;

export const API_BASE_URL = resolveApiBaseUrl(
  typeof env?.VITE_API_BASE_URL === 'string' ? env.VITE_API_BASE_URL : undefined,
  Boolean(env?.PROD),
);

const AUTH_TOKEN_STORAGE_KEY = 'dpr_access_token';
const REFRESH_TOKEN_STORAGE_KEY = 'dpr_refresh_token';
const REMEMBER_ME_STORAGE_KEY = 'dpr_remember_me';
const unauthorizedListeners = new Set<() => void>();
let activeRefreshPromise: Promise<boolean> | null = null;

export function subscribeToUnauthorized(listener: () => void): () => void {
  unauthorizedListeners.add(listener);
  return () => {
    unauthorizedListeners.delete(listener);
  };
}

export function isRememberMeEnabled(): boolean {
  try {
    return window.localStorage.getItem(REMEMBER_ME_STORAGE_KEY) === '1';
  } catch {
    return false;
  }
}

export function getAuthToken(): string | null {
  try {
    return (
      window.sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY) ??
      window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY)
    );
  } catch {
    return null;
  }
}

export function getRefreshToken(): string | null {
  try {
    return (
      window.sessionStorage.getItem(REFRESH_TOKEN_STORAGE_KEY) ??
      window.localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)
    );
  } catch {
    return null;
  }
}

export function setAuthToken(
  token: string,
  refreshToken?: string | null,
  rememberMe = false,
): void {
  try {
    clearAuthToken();
    const target = rememberMe ? window.localStorage : window.sessionStorage;
    target.setItem(AUTH_TOKEN_STORAGE_KEY, token);
    if (refreshToken) {
      target.setItem(REFRESH_TOKEN_STORAGE_KEY, refreshToken);
    }
    if (rememberMe) {
      window.localStorage.setItem(REMEMBER_ME_STORAGE_KEY, '1');
    }
  } catch {
    // Ignore storage quota / SSR errors.
  }
}

export function clearAuthToken(): void {
  try {
    window.sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
    window.sessionStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
    window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
    window.localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
    window.localStorage.removeItem(REMEMBER_ME_STORAGE_KEY);
  } catch {
    // Ignore storage errors.
  }
}

export async function tryRefreshAccessToken(): Promise<boolean> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) return false;
  if (activeRefreshPromise) return activeRefreshPromise;

  activeRefreshPromise = (async () => {
    try {
      const resp = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!resp.ok) {
        clearAuthToken();
        return false;
      }
      const data = (await parseJsonResponse<{
        access_token: string;
        refresh_token?: string | null;
        remember_me?: boolean;
      }>(resp)) as {
        access_token: string;
        refresh_token?: string | null;
        remember_me?: boolean;
      };
      setAuthToken(
        data.access_token,
        data.refresh_token ?? refreshToken,
        Boolean(data.remember_me ?? isRememberMeEnabled()),
      );
      return true;
    } catch {
      return false;
    } finally {
      activeRefreshPromise = null;
    }
  })();

  return activeRefreshPromise;
}

function handleUnauthorizedResponse(cleanPath: string, hadToken: boolean): void {
  clearAuthToken();
  const isAuthEndpoint =
    cleanPath === '/auth/login' ||
    cleanPath === '/auth/register' ||
    cleanPath === '/auth/google' ||
    cleanPath === '/auth/guest' ||
    cleanPath === '/auth/refresh';
  if (!isAuthEndpoint || hadToken) {
    for (const listener of unauthorizedListeners) {
      try {
        listener();
      } catch {
        // Ignore listener errors.
      }
    }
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
  const hadToken = Boolean(getAuthToken());
  const requestSignal =
    options.signal ??
    (typeof AbortSignal !== 'undefined' &&
    typeof AbortSignal.timeout === 'function'
      ? AbortSignal.timeout(30000)
      : undefined);
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${cleanPath}`, {
      ...options,
      signal: requestSignal,
      headers: buildAuthHeaders(options.headers),
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'TimeoutError') {
      throw new ApiHttpError(
        'Backend API request timed out. The server may be waking up or overloaded; please retry.',
        0,
        'unreachable',
      );
    }
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err;
    }
    throw await classifyNetworkOrCorsError(API_BASE_URL);
  }
  if (!response.ok) {
    const isAuthPath = cleanPath.startsWith('/auth/');
    if (response.status === 401 && !isAuthPath && (await tryRefreshAccessToken())) {
      const retryResp = await fetch(`${API_BASE_URL}${cleanPath}`, {
        ...options,
        headers: buildAuthHeaders(options.headers),
      });
      if (retryResp.ok) {
        return parseJsonResponse<T>(retryResp);
      }
      response = retryResp;
    }
    if (response.status === 401) {
      handleUnauthorizedResponse(cleanPath, hadToken);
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
  const hadToken = Boolean(getAuthToken());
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
    const isAuthPath = cleanPath.startsWith('/auth/');
    if (response.status === 401 && !isAuthPath && (await tryRefreshAccessToken())) {
      const retryResp = await fetch(`${API_BASE_URL}${cleanPath}`, {
        method: 'GET',
        headers: buildAuthHeaders(),
        signal,
      });
      if (retryResp.ok) {
        return retryResp.blob();
      }
      response = retryResp;
    }
    if (response.status === 401) {
      handleUnauthorizedResponse(cleanPath, hadToken);
    }
    throw new ApiHttpError(
      await parseErrorResponse(response, fallbackError),
      response.status,
      classifyHttpErrorKind(response.status),
    );
  }
  return response.blob();
}

export interface UploadProgressCallbacks {
  onUploadProgress?: (pct: number) => void;
  onUploadTransferComplete?: () => void;
}

/**
 * Unified authenticated multipart/form-data upload helper using XHR for
 * byte-level upload progress while sharing token injection, 401 session
 * invalidation, and error classification with `requestJson`.
 */
export function requestFormDataWithProgress<T>(
  path: string,
  formData: FormData,
  options?: {
    callbacks?: UploadProgressCallbacks;
    signal?: AbortSignal;
    fallbackError?: string;
    requireAuth?: boolean;
  },
): Promise<T> {
  const cleanPath = path.startsWith('/') ? path : `/${path}`;
  const fallbackPrefix = options?.fallbackError ?? 'Upload failed';
  const requireAuth = options?.requireAuth ?? true;

  return new Promise((resolve, reject) => {
    const configError = detectApiConfigurationError(
      API_BASE_URL,
      typeof window !== 'undefined' ? window.location.origin : undefined,
    );
    if (configError) {
      reject(new ApiHttpError(configError, 0, 'unconfigured'));
      return;
    }

    const token = getAuthToken();
    if (requireAuth && !token) {
      reject(
        new ApiHttpError(
          'Authentication credentials were not provided. Please sign in to continue.',
          401,
          'unauthorized',
        ),
      );
      return;
    }

    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_BASE_URL}${cleanPath}`);
    if (token) {
      xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    }

    const signal = options?.signal;
    const onAbort = () => {
      xhr.abort();
      reject(new Error('Upload was aborted.'));
    };

    if (signal) {
      if (signal.aborted) {
        reject(new Error('Upload was aborted.'));
        return;
      }
      signal.addEventListener('abort', onAbort, { once: true });
    }

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) {
        const pct = Math.min(100, Math.round((event.loaded / event.total) * 100));
        options?.callbacks?.onUploadProgress?.(pct);
      }
    };

    xhr.upload.onload = () => {
      options?.callbacks?.onUploadProgress?.(100);
      options?.callbacks?.onUploadTransferComplete?.();
    };

    xhr.onerror = () => {
      signal?.removeEventListener('abort', onAbort);
      void classifyNetworkOrCorsError(API_BASE_URL).then(reject);
    };

    xhr.onload = () => {
      signal?.removeEventListener('abort', onAbort);
      const fallback = `${fallbackPrefix} (HTTP ${xhr.status})`;
      const contentType = xhr.getResponseHeader('content-type') || '';

      if (xhr.status >= 200 && xhr.status < 300) {
        if (looksLikeHtmlPayload(xhr.responseText || '', contentType)) {
          reject(
            new ApiHttpError(
              'Received HTML instead of JSON from the API. Verify VITE_API_BASE_URL points to the backend API.',
              xhr.status || 502,
              'invalid_response',
            ),
          );
          return;
        }
        try {
          const parsed = JSON.parse(xhr.responseText) as T;
          resolve(parsed);
        } catch {
          reject(
            new ApiHttpError(
              'Backend returned malformed non-JSON response.',
              xhr.status || 502,
              'invalid_response',
            ),
          );
        }
        return;
      }

      if (xhr.status === 401) {
        handleUnauthorizedResponse(cleanPath, Boolean(token));
      }
      const errKind = classifyHttpErrorKind(xhr.status);

      if (looksLikeHtmlPayload(xhr.responseText || '', contentType)) {
        reject(
          new ApiHttpError(
            `${fallback}: Received HTML instead of JSON (verify VITE_API_BASE_URL points to the FastAPI backend).`,
            xhr.status,
            'invalid_response',
          ),
        );
        return;
      }

      if (contentType.includes('application/json')) {
        try {
          const body: unknown = JSON.parse(xhr.responseText);
          reject(
            new ApiHttpError(
              extractApiErrorDetail(body, fallback),
              xhr.status,
              errKind,
            ),
          );
          return;
        } catch {
          // Fall through to plain-text handling.
        }
      }

      const plainText = (xhr.responseText || '').trim();
      reject(
        new ApiHttpError(
          plainText ? `${fallback}: ${plainText.slice(0, 200)}` : fallback,
          xhr.status,
          errKind,
        ),
      );
    };

    xhr.send(formData);
  });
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
  if (!getAuthToken()) {
    throw new ApiHttpError(
      'Authentication credentials were not provided. Please sign in to continue.',
      401,
      'unauthorized',
    );
  }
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
