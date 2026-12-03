import {
  API_BASE_URL,
  parseErrorResponse,
  PendingBackendEndpointError,
} from './api';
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

  const response = await fetch(`${API_BASE_URL}${path}`, { signal });
  if (!response.ok) {
    if ([404, 405, 501].includes(response.status)) {
      throw new PendingBackendEndpointError(path, response.status);
    }
    throw new Error(
      await parseErrorResponse(
        response,
        'Failed to fetch extracted engineering parameters',
      ),
    );
  }

  return response.json() as Promise<ExtractionRecord>;
}
