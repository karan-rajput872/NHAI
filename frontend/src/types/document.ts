export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface PageText {
  page_number: number;
  text: string;
  char_count: number;
}

export interface DocumentProcessResponse {
  document_name: string;
  file_size_bytes: number;
  page_count: number;
  total_characters: number;
  pages: PageText[];
  processed_at: string;
}

export type NavSection = 'overview' | 'upload' | 'status' | 'validation';
