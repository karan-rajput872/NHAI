import {
  API_BASE_URL,
  extractApiErrorDetail,
  parseErrorResponse,
  PendingBackendEndpointError,
} from './api';
import type { DocumentProcessResponse, PageText } from '../types/document';
import type {
  BackendConfig,
  DocumentSummary,
  DprVolumeType,
  IngestionJob,
} from '../types/dpr';

/**
 * Verified against backend/app/main.py & backend/app/api/routes/:
 * Only GET /api/v1/health and POST /api/v1/documents/process exist today.
 * Proposed endpoints below remain disabled by default to avoid 404 requests.
 */
export const CONFIG_API_AVAILABLE =
  import.meta.env.VITE_ENABLE_CONFIG_API === 'true';

export const PROJECT_DOCUMENTS_API_AVAILABLE =
  import.meta.env.VITE_ENABLE_PROJECT_DOCUMENTS_API === 'true';

export const DOCUMENT_STREAM_API_AVAILABLE =
  import.meta.env.VITE_ENABLE_DOCUMENT_STREAM_API === 'true';

export const DEFAULT_MAX_UPLOAD_SIZE_MB = 25;

export function getConfiguredMaxUploadSizeMb(): number {
  const raw = import.meta.env.VITE_MAX_UPLOAD_SIZE_MB;
  const parsed = raw ? Number(raw) : NaN;
  return Number.isFinite(parsed) && parsed > 0
    ? parsed
    : DEFAULT_MAX_UPLOAD_SIZE_MB;
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1)} KB`;
  const mb = kb / 1024;
  return `${mb.toFixed(2)} MB`;
}

/**
 * Live backend integration: POST /api/v1/documents/process via XHR
 * so real byte-transfer progress (0-100%) can be observed separately from
 * server-side PyMuPDF processing.
 */
export function processDocumentWithProgress(
  file: File,
  callbacks?: {
    onUploadProgress?: (pct: number) => void;
    onUploadTransferComplete?: () => void;
  },
  signal?: AbortSignal,
): Promise<DocumentProcessResponse> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_BASE_URL}/documents/process`);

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
        callbacks?.onUploadProgress?.(pct);
      }
    };

    xhr.upload.onload = () => {
      callbacks?.onUploadProgress?.(100);
      callbacks?.onUploadTransferComplete?.();
    };

    xhr.onerror = () => {
      signal?.removeEventListener('abort', onAbort);
      reject(
        new Error(
          'Network error while uploading PDF to backend. Verify the FastAPI server is reachable.',
        ),
      );
    };

    xhr.onload = () => {
      signal?.removeEventListener('abort', onAbort);
      const fallback = `Document processing failed (HTTP ${xhr.status})`;
      const contentType = xhr.getResponseHeader('content-type') || '';

      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const parsed = JSON.parse(xhr.responseText) as DocumentProcessResponse;
          resolve(parsed);
        } catch {
          reject(new Error('Backend returned malformed JSON response.'));
        }
        return;
      }

      if (contentType.includes('application/json')) {
        try {
          const body: unknown = JSON.parse(xhr.responseText);
          reject(new Error(extractApiErrorDetail(body, fallback)));
          return;
        } catch {
          // Fall through to plain-text handling.
        }
      }

      const plainText = (xhr.responseText || '').trim();
      reject(
        new Error(plainText ? `${fallback}: ${plainText.slice(0, 200)}` : fallback),
      );
    };

    const formData = new FormData();
    formData.append('file', file);
    xhr.send(formData);
  });
}

// ============================================================================
// PENDING BACKEND DOCUMENT ENDPOINTS (Guarded until implemented)
// ============================================================================

/** @pendingBackend Requires GET /api/v1/config */
export async function getBackendUploadConfig(
  signal?: AbortSignal,
): Promise<BackendConfig> {
  if (!CONFIG_API_AVAILABLE) {
    throw new PendingBackendEndpointError('/config', 501);
  }
  const response = await fetch(`${API_BASE_URL}/config`, { signal });
  if (!response.ok) {
    if ([404, 405, 501].includes(response.status)) {
      throw new PendingBackendEndpointError('/config', response.status);
    }
    throw new Error(
      await parseErrorResponse(response, 'Failed to fetch upload config'),
    );
  }
  return response.json() as Promise<BackendConfig>;
}

/** @pendingBackend Requires GET /api/v1/projects/{project_id}/documents */
export async function listProjectDocuments(
  projectId: string,
  signal?: AbortSignal,
): Promise<DocumentSummary[]> {
  const path = `/projects/${encodeURIComponent(projectId)}/documents`;
  if (!PROJECT_DOCUMENTS_API_AVAILABLE) {
    throw new PendingBackendEndpointError(path, 501);
  }
  const response = await fetch(`${API_BASE_URL}${path}`, { signal });
  if (!response.ok) {
    if ([404, 405, 501].includes(response.status)) {
      throw new PendingBackendEndpointError(path, response.status);
    }
    throw new Error(
      await parseErrorResponse(response, 'Failed to list project documents'),
    );
  }
  return response.json() as Promise<DocumentSummary[]>;
}

/** @pendingBackend Requires POST /api/v1/projects/{project_id}/documents */
export async function uploadProjectDocumentAsync(
  projectId: string,
  file: File,
  volumeType: DprVolumeType,
  signal?: AbortSignal,
): Promise<IngestionJob> {
  const path = `/projects/${encodeURIComponent(projectId)}/documents`;
  if (!PROJECT_DOCUMENTS_API_AVAILABLE) {
    throw new PendingBackendEndpointError(path, 501);
  }
  const formData = new FormData();
  formData.append('file', file);
  formData.append('volume_type', volumeType);
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'POST',
    body: formData,
    signal,
  });
  if (!response.ok) {
    if ([404, 405, 501].includes(response.status)) {
      throw new PendingBackendEndpointError(path, response.status);
    }
    throw new Error(
      await parseErrorResponse(response, 'Failed to upload project document'),
    );
  }
  return response.json() as Promise<IngestionJob>;
}

/** @pendingBackend Requires GET /api/v1/jobs/{job_id} */
export async function getIngestionJobStatus(
  jobId: string,
  signal?: AbortSignal,
): Promise<IngestionJob> {
  const path = `/jobs/${encodeURIComponent(jobId)}`;
  if (!PROJECT_DOCUMENTS_API_AVAILABLE) {
    throw new PendingBackendEndpointError(path, 501);
  }
  const response = await fetch(`${API_BASE_URL}${path}`, { signal });
  if (!response.ok) {
    if ([404, 405, 501].includes(response.status)) {
      throw new PendingBackendEndpointError(path, response.status);
    }
    throw new Error(
      await parseErrorResponse(response, 'Failed to check job status'),
    );
  }
  return response.json() as Promise<IngestionJob>;
}

/** @pendingBackend Requires GET /api/v1/documents/{document_id}/pages */
export async function getDocumentPages(
  documentId: string,
  signal?: AbortSignal,
): Promise<PageText[]> {
  const path = `/documents/${encodeURIComponent(documentId)}/pages`;
  if (!DOCUMENT_STREAM_API_AVAILABLE) {
    throw new PendingBackendEndpointError(path, 501);
  }
  const response = await fetch(`${API_BASE_URL}${path}`, { signal });
  if (!response.ok) {
    if ([404, 405, 501].includes(response.status)) {
      throw new PendingBackendEndpointError(path, response.status);
    }
    throw new Error(
      await parseErrorResponse(response, 'Failed to fetch document pages'),
    );
  }
  return response.json() as Promise<PageText[]>;
}

/** @pendingBackend Requires GET /api/v1/documents/{document_id}/file */
export function getDocumentStreamUrl(documentId: string): string | null {
  if (!DOCUMENT_STREAM_API_AVAILABLE) {
    return null;
  }
  return `${API_BASE_URL}/documents/${encodeURIComponent(documentId)}/file`;
}
