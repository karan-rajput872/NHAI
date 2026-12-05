import { requestJson } from './api';
import type {
  EngineeringDomain,
  ExtractedParameter,
  ExtractionRecord,
  ExtractionStatus,
} from '../types/extraction';

export const EXTRACTION_API_AVAILABLE = true;

interface BackendProjectExtractedEntityItem {
  id: string;
  document_id: string;
  original_filename: string;
  entity_type: string;
  entity_subtype: string | null;
  field_name: string;
  raw_value: string;
  normalized_value: string | null;
  normalized_unit: string | null;
  attributes: Record<string, unknown> | null;
  page_number: number | null;
  source_table_id: string | null;
  source_row_index: number | null;
  source_text: string;
  extraction_method: string;
  confidence: number;
  extraction_status: string;
}

interface BackendProjectExtractionResponse {
  project_id: string;
  project_name: string;
  total_documents: number;
  documents_extracted: number;
  total_entities: number;
  updated_at: string | null;
  items: BackendProjectExtractedEntityItem[];
}

function mapEntityTypeToDomain(entityType: string): EngineeringDomain {
  switch (entityType) {
    case 'project_metadata':
    case 'chainage':
      return 'project_alignment';
    case 'road_geometry':
      return 'road_geometry';
    case 'pavement_design':
      return 'pavement_design';
    case 'structure':
      return 'bridges_structures';
    case 'traffic_survey':
      return 'traffic_transportation';
    case 'boq_schedule':
    case 'cost_estimate':
      return 'boq_cost_estimates';
    default:
      return 'project_alignment';
  }
}

function mapExtractionStatus(status: string): ExtractionStatus {
  if (
    status === 'extracted' ||
    status === 'partial' ||
    status === 'pending' ||
    status === 'failed' ||
    status === 'unverified'
  ) {
    return status;
  }
  if (status === 'ambiguous' || status === 'needs_ocr') {
    return 'partial';
  }
  if (status === 'error') {
    return 'failed';
  }
  return 'extracted';
}

function mapBackendExtractionToRecord(
  data: BackendProjectExtractionResponse,
): ExtractionRecord {
  const parameters: ExtractedParameter[] = data.items.map((item) => ({
    parameter_id: item.id,
    parameter_name: item.field_name,
    domain: mapEntityTypeToDomain(item.entity_type),
    extracted_value: item.normalized_value ?? item.raw_value,
    unit: item.normalized_unit ?? null,
    source_document_id: item.document_id,
    source_document_name: item.original_filename,
    page_number: item.page_number,
    section_reference: item.entity_subtype ?? item.entity_type,
    table_reference: item.source_table_id,
    row_index: item.source_row_index,
    source_snippet: item.source_text,
    confidence: item.confidence,
    extraction_status: mapExtractionStatus(item.extraction_status),
    evidence: [
      {
        evidence_id: item.id,
        document_id: item.document_id,
        document_name: item.original_filename,
        page_number: item.page_number,
        section_reference: item.entity_subtype ?? item.entity_type,
        table_id: item.source_table_id,
        row_index: item.source_row_index,
        source_snippet: item.source_text,
      },
    ],
  }));

  return {
    project_id: data.project_id,
    extraction_status:
      data.total_entities > 0
        ? 'completed'
        : data.total_documents > 0
          ? 'not_started'
          : 'not_started',
    total_parameters: data.total_entities,
    documents_processed: data.documents_extracted,
    updated_at: data.updated_at,
    parameters,
  };
}

export async function getProjectExtraction(
  projectId: string,
  signal?: AbortSignal,
): Promise<ExtractionRecord> {
  const data = await requestJson<BackendProjectExtractionResponse>(
    `/projects/${encodeURIComponent(projectId)}/extraction`,
    { signal },
    'Failed to fetch extracted engineering parameters',
    true,
  );
  return mapBackendExtractionToRecord(data);
}

export async function runProjectExtraction(
  projectId: string,
): Promise<ExtractionRecord> {
  const data = await requestJson<BackendProjectExtractionResponse>(
    `/projects/${encodeURIComponent(projectId)}/extract`,
    { method: 'POST' },
    'Failed to run structured engineering extraction',
    true,
  );
  return mapBackendExtractionToRecord(data);
}
