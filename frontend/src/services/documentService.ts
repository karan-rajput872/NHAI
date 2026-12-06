import {
  API_BASE_URL,
  PendingBackendEndpointError,
  requestBlob,
  requestFormDataWithProgress,
  requestJson,
  type UploadProgressCallbacks,
} from './api';
import type { DocumentProcessResponse, PageText } from '../types/document';
import type {
  BackendConfig,
  DocumentSummary,
  DprVolumeType,
  IngestionJob,
} from '../types/dpr';

const viteEnv = (
  import.meta as ImportMeta & { env?: Record<string, string | undefined> }
).env;

/**
 * Verified against backend/app/main.py & backend/app/api/routes/:
 * Only GET /api/v1/health and POST /api/v1/documents/process exist today.
 * Proposed endpoints below remain disabled by default to avoid 404 requests.
 */
export const CONFIG_API_AVAILABLE =
  viteEnv?.VITE_ENABLE_CONFIG_API === 'true';

export const PROJECT_DOCUMENTS_API_AVAILABLE =
  viteEnv?.VITE_ENABLE_PROJECT_DOCUMENTS_API !== 'false';

export const DOCUMENT_STREAM_API_AVAILABLE =
  viteEnv?.VITE_ENABLE_DOCUMENT_STREAM_API === 'true';

export const DEFAULT_MAX_UPLOAD_SIZE_MB = 25;

export function getConfiguredMaxUploadSizeMb(): number {
  const raw = viteEnv?.VITE_MAX_UPLOAD_SIZE_MB;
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
 * Live backend integration: POST /api/v1/documents/process via the unified
 * authenticated API client (`requestFormDataWithProgress`) so real
 * byte-transfer progress (0-100%) and Bearer auth/401 handling share one path.
 */
export function processDocumentWithProgress(
  file: File,
  callbacks?: UploadProgressCallbacks,
  signal?: AbortSignal,
): Promise<DocumentProcessResponse> {
  const formData = new FormData();
  formData.append('file', file);

  return requestFormDataWithProgress<DocumentProcessResponse>(
    '/documents/process',
    formData,
    {
      callbacks,
      signal,
      fallbackError: 'Document processing failed',
      requireAuth: true,
    },
  );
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
  return requestJson<BackendConfig>(
    '/config',
    { signal },
    'Failed to fetch upload config',
    true,
  );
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
  const payload = await requestJson<{
    items?: Array<{
      id: string;
      project_id?: string | null;
      original_filename: string;
      document_type: string;
      file_size_bytes: number;
      page_count: number;
      table_count?: number;
      status: string;
      processed_at?: string | null;
      uploaded_at: string;
    }>;
  }>(path, { signal }, 'Failed to list project documents', true);

  return (payload.items ?? []).map((doc) => ({
    document_id: doc.id,
    project_id: doc.project_id ?? projectId,
    document_name: doc.original_filename,
    volume_type: (doc.document_type as DprVolumeType) || 'main_report',
    file_size_bytes: doc.file_size_bytes,
    page_count: doc.page_count,
    scanned_pages_count: 0,
    table_count: doc.table_count ?? 0,
    status: (doc.status as DocumentSummary['status']) || 'completed',
    processed_at: doc.processed_at || doc.uploaded_at,
  }));
}

function mapVolumeTypeToBackendDocumentType(volumeType: DprVolumeType): string {
  if (volumeType === 'main_report') return 'report';
  if (volumeType === 'survey_investigation' || volumeType === 'annexure') {
    return 'other';
  }
  return volumeType;
}

export interface BackendDocumentUploadResponse {
  id: string;
  project_id: string | null;
  owner_user_id: string | null;
  original_filename: string;
  document_type: string;
  file_size_bytes: number;
  page_count: number;
  total_characters: number;
  table_count: number;
  status: string;
  uploaded_at: string;
  processed_at: string | null;
}

export function uploadDocumentWithProgress(
  file: File,
  volumeType: DprVolumeType,
  projectId: string,
  callbacks?: UploadProgressCallbacks,
  signal?: AbortSignal,
): Promise<BackendDocumentUploadResponse> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('document_type', mapVolumeTypeToBackendDocumentType(volumeType));
  if (projectId && projectId !== 'default') {
    formData.append('project_id', projectId);
  }
  return requestFormDataWithProgress<BackendDocumentUploadResponse>(
    '/documents',
    formData,
    {
      callbacks,
      signal,
      fallbackError: 'Document upload failed',
      requireAuth: true,
    },
  );
}

export async function downloadDocumentBlob(documentId: string): Promise<Blob> {
  return requestBlob(
    `/documents/${encodeURIComponent(documentId)}/download`,
    'Failed to download document',
  );
}

export async function uploadProjectDocumentAsync(
  projectId: string,
  file: File,
  volumeType: DprVolumeType,
  signal?: AbortSignal,
): Promise<IngestionJob> {
  const path = '/documents';
  if (!PROJECT_DOCUMENTS_API_AVAILABLE) {
    throw new PendingBackendEndpointError(path, 501);
  }
  const formData = new FormData();
  formData.append('file', file);
  formData.append('document_type', mapVolumeTypeToBackendDocumentType(volumeType));
  if (projectId && projectId !== 'default') {
    formData.append('project_id', projectId);
  }
  return requestJson<IngestionJob>(
    path,
    {
      method: 'POST',
      body: formData,
      signal,
    },
    'Failed to upload project document',
    true,
  );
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
  return requestJson<IngestionJob>(
    path,
    { signal },
    'Failed to check job status',
    true,
  );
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
  return requestJson<PageText[]>(
    path,
    { signal },
    'Failed to fetch document pages',
    true,
  );
}

/** @pendingBackend Requires GET /api/v1/documents/{document_id}/file */
export function getDocumentStreamUrl(documentId: string): string | null {
  if (!DOCUMENT_STREAM_API_AVAILABLE) {
    return null;
  }
  return `${API_BASE_URL}/documents/${encodeURIComponent(documentId)}/file`;
}
