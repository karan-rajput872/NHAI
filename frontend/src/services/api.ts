import type {
  DocumentDeleteResponse,
  DocumentDetailResponse,
  DocumentListResponse,
  DocumentStatus,
  DocumentType,
  DocumentUploadResponse,
  HealthStatus,
  PageDetailResponse,
  PageListResponse,
  TableListResponse,
} from '../types/document';

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') ||
  'http://127.0.0.1:8000/api/v1';

async function parseErrorDetail(
  response: Response,
  fallback: string,
): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    if (body.detail) {
      return body.detail;
    }
  } catch {
    // Keep fallback if body is not JSON.
  }
  return `${fallback} (HTTP ${response.status})`;
}

export async function fetchHealth(): Promise<HealthStatus> {
  const response = await fetch(`${API_BASE_URL}/health`);
  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }
  return response.json() as Promise<HealthStatus>;
}

export async function uploadDocument(
  file: File,
  documentType: DocumentType,
): Promise<DocumentUploadResponse> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('document_type', documentType);

  const response = await fetch(`${API_BASE_URL}/documents`, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    throw new Error(
      await parseErrorDetail(response, 'Document upload failed'),
    );
  }
  return response.json() as Promise<DocumentUploadResponse>;
}

export interface ListDocumentsParams {
  page?: number;
  pageSize?: number;
  search?: string;
  documentType?: DocumentType | '';
  status?: DocumentStatus | '';
}

export async function fetchDocuments(
  params: ListDocumentsParams = {},
): Promise<DocumentListResponse> {
  const query = new URLSearchParams();
  query.set('page', String(params.page ?? 1));
  query.set('page_size', String(params.pageSize ?? 10));
  if (params.search?.trim()) query.set('search', params.search.trim());
  if (params.documentType) query.set('document_type', params.documentType);
  if (params.status) query.set('status', params.status);

  const response = await fetch(`${API_BASE_URL}/documents?${query.toString()}`);
  if (!response.ok) {
    throw new Error(
      await parseErrorDetail(response, 'Failed to load documents'),
    );
  }
  return response.json() as Promise<DocumentListResponse>;
}

export async function fetchDocumentDetail(
  documentId: string,
): Promise<DocumentDetailResponse> {
  const response = await fetch(`${API_BASE_URL}/documents/${documentId}`);
  if (!response.ok) {
    throw new Error(
      await parseErrorDetail(response, 'Failed to load document details'),
    );
  }
  return response.json() as Promise<DocumentDetailResponse>;
}

export async function fetchDocumentPages(
  documentId: string,
  page = 1,
  pageSize = 100,
): Promise<PageListResponse> {
  const response = await fetch(
    `${API_BASE_URL}/documents/${documentId}/pages?page=${page}&page_size=${pageSize}`,
  );
  if (!response.ok) {
    throw new Error(
      await parseErrorDetail(response, 'Failed to load document pages'),
    );
  }
  return response.json() as Promise<PageListResponse>;
}

export async function fetchPageText(
  documentId: string,
  pageNumber: number,
): Promise<PageDetailResponse> {
  const response = await fetch(
    `${API_BASE_URL}/documents/${documentId}/pages/${pageNumber}`,
  );
  if (!response.ok) {
    throw new Error(
      await parseErrorDetail(response, 'Failed to load page text'),
    );
  }
  return response.json() as Promise<PageDetailResponse>;
}

export async function fetchDocumentTables(
  documentId: string,
  pageNumber?: number,
): Promise<TableListResponse> {
  const query = pageNumber ? `?page_number=${pageNumber}` : '';
  const response = await fetch(
    `${API_BASE_URL}/documents/${documentId}/tables${query}`,
  );
  if (!response.ok) {
    throw new Error(
      await parseErrorDetail(response, 'Failed to load extracted tables'),
    );
  }
  return response.json() as Promise<TableListResponse>;
}

export async function deleteDocumentById(
  documentId: string,
): Promise<DocumentDeleteResponse> {
  const response = await fetch(`${API_BASE_URL}/documents/${documentId}`, {
    method: 'DELETE',
  });
  if (!response.ok) {
    throw new Error(
      await parseErrorDetail(response, 'Failed to delete document'),
    );
  }
  return response.json() as Promise<DocumentDeleteResponse>;
}
