import { requestBlob, requestJson } from './api';

export interface ProjectRiskItem {
  id: string;
  project_id: string;
  title: string;
  description: string;
  risk_category: string;
  status: string;
  system_score: number | null;
  system_priority: string;
  human_priority_override: string | null;
  effective_priority: string;
  risk_model_version: string;
  evidence_confidence: number | null;
  version: number;
  source_finding_ids: string[];
  source_document_ids: string[];
}

export interface ProjectRiskListResponse {
  project_id: string;
  project_name: string;
  items: ProjectRiskItem[];
  total_records: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ExecutiveSummaryResponse {
  project_id: string;
  project_name: string;
  generated_at: string;
  risk_model_version: string;
  disclaimer: string;
  documents_assessed: number;
  total_validation_findings: number;
  total_risks: number;
  risk_counts_by_priority: Record<string, number>;
  risk_counts_by_status: Record<string, number>;
  high_priority_unresolved_count: number;
  review_counts_by_status: Record<string, number>;
  unassigned_reviews: number;
  correlation_group_count: number;
  recent_trend_counts: Record<string, number>;
  low_confidence_finding_count: number;
}

export interface RiskCorrelationGroup {
  id: string;
  match_classification: string;
  confidence: number | null;
  matching_rationale: string;
  related_risk_ids: string[];
  source_document_ids: string[];
}

export interface ReviewAnalyticsResponse {
  total_reviews: number;
  unassigned_reviews: number;
  time_unit: string;
  avg_time_to_first_action_hours: number | null;
  avg_time_to_resolution_hours: number | null;
  median_time_to_resolution_hours: number | null;
  longest_open_review_hours: number | null;
}

export interface ReviewBottleneckItem {
  bottleneck_type: string;
  review_id: string;
  rule_id: string;
  status: string;
  detail: string;
}

export interface ReviewBottlenecksResponse {
  project_id: string;
  total_bottlenecks: number;
  items: ReviewBottleneckItem[];
}

export interface RiskTrendsResponse {
  project_id: string;
  baseline_at: string | null;
  total_events: number;
  counts_by_event_type: Record<string, number>;
  model_versions_observed: string[];
}

export interface AdminDiagnosticsResponse {
  timestamp: string;
  application: { name: string; version: string; environment: string };
  database: {
    dialect: string;
    connected: boolean;
    current_migration_revision: string | null;
    expected_head_revision: string;
    migration_current: boolean;
    postgresql_runtime_status: string;
  };
  storage: {
    upload_dir_available: boolean;
    quarantine_dir_available: boolean;
    cleanup_enabled: boolean;
    active_quarantined_items: number;
  };
  integrations: {
    ocr: { configured: boolean; available: boolean; status: string };
    ai_provider: { configured: boolean; mode: string };
  };
}

export async function assessProjectRisks(projectId: string): Promise<void> {
  await requestJson(
    `/projects/${encodeURIComponent(projectId)}/risks/assess`,
    { method: 'POST' },
    'Failed to assess project risks',
  );
}

export async function correlateProjectRisks(projectId: string): Promise<RiskCorrelationGroup[]> {
  return requestJson<RiskCorrelationGroup[]>(
    `/projects/${encodeURIComponent(projectId)}/risks/correlate`,
    { method: 'POST' },
    'Failed to correlate project risks',
  );
}

export async function fetchProjectRisks(
  projectId: string,
  page = 1,
  pageSize = 20,
  signal?: AbortSignal,
): Promise<ProjectRiskListResponse> {
  return requestJson<ProjectRiskListResponse>(
    `/projects/${encodeURIComponent(projectId)}/risks?page=${page}&page_size=${pageSize}`,
    { signal },
    'Failed to load project risks',
  );
}

export async function overrideRiskPriority(
  riskId: string,
  newPriority: string,
  expectedVersion: number,
  justification: string,
): Promise<ProjectRiskItem> {
  return requestJson<ProjectRiskItem>(
    `/risks/${encodeURIComponent(riskId)}/override-priority`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        new_priority: newPriority,
        expected_version: expectedVersion,
        justification,
      }),
    },
    'Failed to override risk priority',
  );
}

export async function executeRiskAction(
  riskId: string,
  action: string,
  expectedVersion: number,
  justification: string,
): Promise<ProjectRiskItem> {
  return requestJson<ProjectRiskItem>(
    `/risks/${encodeURIComponent(riskId)}/actions`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        action,
        expected_version: expectedVersion,
        justification,
      }),
    },
    'Failed to update risk lifecycle',
  );
}

export async function fetchExecutiveSummary(
  projectId: string,
  signal?: AbortSignal,
): Promise<ExecutiveSummaryResponse> {
  return requestJson<ExecutiveSummaryResponse>(
    `/projects/${encodeURIComponent(projectId)}/executive-summary`,
    { signal },
    'Failed to load executive summary',
  );
}

export async function fetchProjectCorrelations(
  projectId: string,
  signal?: AbortSignal,
): Promise<RiskCorrelationGroup[]> {
  return requestJson<RiskCorrelationGroup[]>(
    `/projects/${encodeURIComponent(projectId)}/risk-correlations`,
    { signal },
    'Failed to load risk correlations',
  );
}

export async function fetchReviewAnalytics(
  projectId: string,
  signal?: AbortSignal,
): Promise<ReviewAnalyticsResponse> {
  return requestJson<ReviewAnalyticsResponse>(
    `/projects/${encodeURIComponent(projectId)}/analytics/reviews`,
    { signal },
    'Failed to load review analytics',
  );
}

export async function fetchReviewBottlenecks(
  projectId: string,
  signal?: AbortSignal,
): Promise<ReviewBottlenecksResponse> {
  return requestJson<ReviewBottlenecksResponse>(
    `/projects/${encodeURIComponent(projectId)}/analytics/bottlenecks`,
    { signal },
    'Failed to load review bottlenecks',
  );
}

export async function fetchRiskTrends(
  projectId: string,
  signal?: AbortSignal,
): Promise<RiskTrendsResponse> {
  return requestJson<RiskTrendsResponse>(
    `/projects/${encodeURIComponent(projectId)}/risk-trends`,
    { signal },
    'Failed to load risk trends',
  );
}

export async function downloadRiskRegisterReport(
  projectId: string,
  format: 'json' | 'xlsx' | 'pdf',
): Promise<void> {
  const blob = await requestBlob(
    `/projects/${encodeURIComponent(projectId)}/reports/risk-register?format=${format}`,
    `Failed to download ${format.toUpperCase()} risk report`,
  );
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = `risk-register-${projectId}.${format}`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export async function fetchAdminDiagnostics(
  signal?: AbortSignal,
): Promise<AdminDiagnosticsResponse> {
  return requestJson<AdminDiagnosticsResponse>(
    '/admin/diagnostics',
    { signal },
    'Failed to load admin diagnostics',
  );
}
