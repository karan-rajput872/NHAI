import { useCallback, useEffect, useState } from 'react';
import { FolderPlus, GitCompare, Play, RefreshCw } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { PageHeader } from '../components/PageHeader';
import {
  Button,
  EmptyState,
  ErrorState,
  LoadingState,
  StatCard,
  StatusBadge,
} from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';
import { requestJson } from '../services/api';

interface ValidationSourceReference {
  document_id: string;
  page_number: number | null;
  field_name: string;
  raw_value: string;
}

interface ValidationResultItem {
  id: string;
  rule_id: string;
  rule_name: string;
  validation_category: string;
  validation_status: string;
  summary: string;
  explanation: string;
  expected_value: string | null;
  observed_value: string | null;
  difference: string | null;
  source_references: ValidationSourceReference[];
}

interface ProjectValidationListResponse {
  project_id: string;
  project_name: string;
  items: ValidationResultItem[];
  total_records: number;
}

function statusTone(status: string): 'live' | 'failed' | 'warning' | 'pending' {
  if (status === 'PASS') return 'live';
  if (status === 'FAIL' || status === 'ERROR') return 'failed';
  if (status === 'REVIEW_REQUIRED') return 'warning';
  return 'pending';
}

export function CrossDocumentComparisonPage() {
  const { id } = useParams<{ id?: string }>();
  const projectId = id || 'default';
  const { currentUser, isAuthLoading, authError, retryGuestSession } =
    useDprSession();

  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<ProjectValidationListResponse | null>(null);

  const loadComparisons = useCallback(
    async (signal?: AbortSignal) => {
      if (projectId === 'default' || !currentUser) return;
      setLoading(true);
      setError(null);
      try {
        const res = await requestJson<ProjectValidationListResponse>(
          `/projects/${encodeURIComponent(projectId)}/validations?page=1&page_size=50`,
          { signal },
          'Failed to load cross-document comparison results',
          true,
        );
        setData(res);
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setError(
          err instanceof Error
            ? err.message
            : 'Unable to load cross-document comparisons.',
        );
      } finally {
        setLoading(false);
      }
    },
    [projectId, currentUser],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadComparisons(controller.signal);
    return () => controller.abort();
  }, [loadComparisons]);

  async function handleRunValidation() {
    if (projectId === 'default' || !currentUser) return;
    setRunning(true);
    setError(null);
    try {
      await requestJson(
        `/projects/${encodeURIComponent(projectId)}/validate`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({}),
        },
        'Failed to run cross-document validation',
        true,
      );
      await loadComparisons();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Cross-document validation execution failed.',
      );
    } finally {
      setRunning(false);
    }
  }

  if (projectId === 'default') {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Cross-Document Comparison"
          description="Reconcile corridor length, chainages, pavement thickness, structures, and cost totals across DPR volumes."
        />
        <EmptyState
          icon={<GitCompare className="h-5 w-5" />}
          title="No DPR project selected"
          description="Create or select a DPR project to reconcile values across uploaded DPR documents."
          action={
            <Link to="/projects/new">
              <Button
                variant="primary"
                size="sm"
                leftIcon={<FolderPlus className="h-3.5 w-3.5" />}
              >
                Create DPR Project
              </Button>
            </Link>
          }
        />
      </div>
    );
  }

  if (authError) {
    return (
      <ErrorState
        title="Guest workspace unavailable"
        message={authError}
        onRetry={retryGuestSession}
      />
    );
  }

  if (isAuthLoading || !currentUser || loading) {
    return <LoadingState label="Loading cross-document comparison matrix..." />;
  }

  const items = data?.items ?? [];
  const crossDocItems = items.filter(
    (item) => (item.source_references?.length ?? 0) > 1,
  );
  const displayItems = crossDocItems.length > 0 ? crossDocItems : items;
  const passCount = displayItems.filter(
    (i) => i.validation_status === 'PASS',
  ).length;
  const failCount = displayItems.filter(
    (i) => i.validation_status === 'FAIL',
  ).length;
  const reviewCount = displayItems.filter(
    (i) => i.validation_status === 'REVIEW_REQUIRED',
  ).length;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cross-Document Comparison"
        description="Deterministic cross-document reconciliation across uploaded DPR volumes using Stage 4 RuleRegistry."
        badgeLabel={`${displayItems.length} Checks`}
        badgeTone={failCount > 0 ? 'warning' : 'live'}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              onClick={() => void loadComparisons()}
            >
              Refresh
            </Button>
            <Button
              variant="primary"
              size="sm"
              loading={running}
              leftIcon={<Play className="h-3.5 w-3.5" />}
              onClick={() => void handleRunValidation()}
            >
              {running ? 'Running Validation...' : 'Run Cross-Document Validation'}
            </Button>
          </div>
        }
      />

      {error && (
        <ErrorState
          title="Cross-document comparison error"
          message={error}
          onRetry={() => void loadComparisons()}
        />
      )}

      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Evaluated Checks" value={displayItems.length} />
        <StatCard label="Consistent (PASS)" value={passCount} />
        <StatCard label="Inconsistencies (FAIL)" value={failCount} />
        <StatCard label="Review Required" value={reviewCount} />
      </section>

      {displayItems.length === 0 ? (
        <EmptyState
          icon={<GitCompare className="h-5 w-5" />}
          title="No cross-document validation results yet"
          description="Upload at least one DPR document and run validation to reconcile parameters across documents."
          action={
            <div className="flex flex-wrap gap-2">
              <Button
                variant="primary"
                size="sm"
                loading={running}
                onClick={() => void handleRunValidation()}
              >
                Run Cross-Document Validation
              </Button>
              <Link to={`/projects/${projectId}/documents`}>
                <Button variant="secondary" size="sm">
                  Go to Document Upload
                </Button>
              </Link>
            </div>
          }
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50 text-slate-600">
              <tr>
                <th className="px-4 py-3 font-semibold">Rule</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold">Expected</th>
                <th className="px-4 py-3 font-semibold">Observed</th>
                <th className="px-4 py-3 font-semibold">Difference</th>
                <th className="px-4 py-3 font-semibold">Sources</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {displayItems.map((item) => (
                <tr key={item.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3">
                    <p className="font-medium text-slate-900">
                      {item.rule_id} — {item.rule_name}
                    </p>
                    <p className="mt-0.5 text-slate-500">{item.summary}</p>
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge
                      tone={statusTone(item.validation_status)}
                      label={item.validation_status}
                    />
                  </td>
                  <td className="px-4 py-3 text-slate-700">
                    {item.expected_value ?? '—'}
                  </td>
                  <td className="px-4 py-3 text-slate-700">
                    {item.observed_value ?? '—'}
                  </td>
                  <td className="px-4 py-3 text-slate-700">
                    {item.difference ?? '—'}
                  </td>
                  <td className="px-4 py-3 text-slate-600">
                    {item.source_references?.length ?? 0} ref(s)
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
