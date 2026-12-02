import type { DocumentProcessResponse, HealthStatus } from '../types/document';

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') ||
  'http://127.0.0.1:8000/api/v1';

export async function fetchHealth(): Promise<HealthStatus> {
  const response = await fetch(`${API_BASE_URL}/health`);
  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }
  return response.json() as Promise<HealthStatus>;
}

export async function processDocument(
  file: File,
): Promise<DocumentProcessResponse> {
  const formData = new FormData();
  formData.append('file', file);

  const response = await fetch(`${API_BASE_URL}/documents/process`, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    let detail = `Document processing failed (HTTP ${response.status})`;
    try {
      const errorBody = (await response.json()) as { detail?: string };
      if (errorBody.detail) {
        detail = errorBody.detail;
      }
    } catch {
      // Keep fallback message when response body is not JSON.
    }
    throw new Error(detail);
  }

  return response.json() as Promise<DocumentProcessResponse>;
}
