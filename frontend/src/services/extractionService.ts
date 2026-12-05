import {
  API_BASE_URL,
  ApiHttpError,
  buildAuthHeaders,
  clearAuthToken,
  parseErrorResponse,
  parseJsonResponse,
  PendingBackendEndpointError,
} from './api';
import { classifyHttpErrorKind } from './apiUtils';
import type { ExtractionRecord } from '../types/extraction';

/**
 * Verified against backend/app/main.py & backend/app/extraction/__init__.py:
 * GET /api/v1/projects/{project_id}/extraction does not exist yet.
 * Set VITE_ENABLE_EXTRACTION_API=true once the backend team exposes this endpoint.
 */
export const EXTRACTION_API_AVAILABLE =
  import.meta.env.VITE_ENABLE_EXTRACTION_API === 'true';

/**
 * Fetch structured engineering extraction results for a DPR project.
 * Does not send HTTP requests until EXTRACTION_API_AVAILABLE is true.
 */
export async function getProjectExtraction(
  projectId: string,
  signal?: AbortSignal,
): Promise<ExtractionRecord> {
  const path = `/projects/${encodeURIComponent(projectId)}/extraction`;
  if (!EXTRACTION_API_AVAILABLE) {
    throw new PendingBackendEndpointError(path, 501);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: buildAuthHeaders(),
    signal,
  });
  if (!response.ok) {
    if (response.status === 401) {
      clearAuthToken();
    }
    if ([404, 405, 501].includes(response.status)) {
      throw new PendingBackendEndpointError(path, response.status);
    }
    throw new ApiHttpError(
      await parseErrorResponse(
        response,
        'Failed to fetch extracted engineering parameters',
      ),
      response.status,
      classifyHttpErrorKind(response.status),
    );
  }

  return parseJsonResponse<ExtractionRecord>(response);
}
