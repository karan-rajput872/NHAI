export type DocumentType =
  | 'report'
  | 'schedule'
  | 'drawing'
  | 'boq'
  | 'estimate'
  | 'other';

export type DocumentStatus =
  | 'uploaded'
  | 'processing'
  | 'completed'
  | 'completed_with_warnings'
  | 'failed';

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface ExtractionSummary {
  pages_inspected: number;
  pages_with_text: number;
  empty_text_pages: number;
  potentially_scanned_pages: number;
  pages_with_tables: number;
  pages_without_tables: number;
  pages_with_table_errors: number;
  total_tables_found: number;
  warnings: string[];
}

export interface DocumentUploadResponse {
  id: string;
  original_filename: string;
  document_type: DocumentType;
  file_size_bytes: number;
  page_count: number;
  total_characters: number;
  table_count: number;
  status: DocumentStatus;
  extraction_summary: ExtractionSummary;
  uploaded_at: string;
  processed_at: string | null;
}

export interface DocumentListItem {
  id: string;
  original_filename: string;
  document_type: DocumentType;
  file_size_bytes: number;
  mime_type: string;
  page_count: number;
  total_characters: number;
  table_count: number;
  warning_count: number;
  status: DocumentStatus;
  extraction_method: string;
  error_message: string | null;
  uploaded_at: string;
  processed_at: string | null;
}

export interface DocumentListResponse {
  items: DocumentListItem[];
  total_records: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface DocumentDetailResponse extends DocumentListItem {
  extraction_summary: ExtractionSummary | null;
  created_at: string;
  updated_at: string;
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

export interface PageSummary {
  id: string;
  page_number: number;
  char_count: number;
  is_empty_text: boolean;
  needs_ocr: boolean;
  extraction_status: string;
  extraction_method: string;
  extracted_at: string;
  error_message: string | null;
}

export interface PageListResponse {
  document_id: string;
  original_filename: string;
  items: PageSummary[];
  total_records: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PageDetailResponse {
  document_id: string;
  original_filename: string;
  page_number: number;
  extracted_text: string;
  char_count: number;
  is_empty_text: boolean;
  needs_ocr: boolean;
  extraction_method: string;
  extraction_status: string;
  extracted_at: string;
  error_message: string | null;
}

export interface TableDataPayload {
  raw_rows: (string | null)[][];
  normalized_rows: string[][];
}

export interface TableItem {
  id: string;
  document_id: string;
  page_number: number;
  table_index: number;
  row_count: number;
  column_count: number;
  table_data: TableDataPayload;
  extraction_method: string;
  extraction_status: string;
  extracted_at: string;
  error_message: string | null;
}

export interface TableListResponse {
  document_id: string;
  original_filename: string;
  page_number: number | null;
  total_tables: number;
  items: TableItem[];
}

export interface DocumentDeleteResponse {
  document_id: string;
  deleted: boolean;
  storage_deleted: boolean;
  message: string;
}

export type NavSection =
  | 'overview'
  | 'upload'
  | 'library'
  | 'detail'
  | 'validation';
