import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AlertTriangle, Download, FolderPlus, RefreshCw, ShieldAlert } from 'lucide-react';
import { PageHeader } from '../components/PageHeader';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { ErrorState } from '../components/ui/ErrorState';
import { LoadingState } from '../components/ui/LoadingState';
import { StatCard } from '../components/ui/StatCard';
import { useDprSession } from '../context/DprSessionContext';
import { ApiHttpError } from '../services/api';
import {
  assessProjectRisks,
  correlateProjectRisks,
  downloadRiskRegisterReport,
  executeRiskAction,
  fetchExecutiveSummary,
  fetchProjectCorrelations,
  fetchProjectRisks,
  fetchReviewAnalytics,
  fetchReviewBottlenecks,
  fetchRiskTrends,
  overrideRiskPriority,
  type ExecutiveSummaryResponse,
  type ProjectRiskItem,
  type ReviewAnalyticsResponse,
  type ReviewBottlenecksResponse,
  type RiskCorrelationGroup,
  type RiskTrendsResponse,
} from '../services/riskService';

export function RiskIntelligencePage() {
  const { id: projectId = 'default' } = useParams<{ id: string }>();
  const { currentUser, isAuthLoading, authError, retryGuestSession } = useDprSession();
  const [loading, setLoading] = useState(true);
  const [mutating, setMutating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [permissionDenied, setPermissionDenied] = useState(false);
  const [unauthenticated, setUnauthenticated] = useState(false);

  const [summary, setSummary] = useState<ExecutiveSummaryResponse | null>(null);
  const [risks, setRisks] = useState<ProjectRiskItem[]>([]);
  const [correlations, setCorrelations] = useState<RiskCorrelationGroup[]>([]);
  const [analytics, setAnalytics] = useState<ReviewAnalyticsResponse | null>(null);
  const [bottlenecks, setBottlenecks] = useState<ReviewBottlenecksResponse | null>(null);
  const [trends, setTrends] = useState<RiskTrendsResponse | null>(null);

  const loadAll = useCallback(async (signal?: AbortSignal) => {
    if (projectId === 'default' || !currentUser) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    setPermissionDenied(false);
    setUnauthenticated(false);
    try {
      const [sum, riskList, corr, ana, bot, tr] = await Promise.all([
        fetchExecutiveSummary(projectId, signal),
        fetchProjectRisks(projectId, 1, 25, signal),
        fetchProjectCorrelations(projectId, signal),
        fetchReviewAnalytics(projectId, signal),
        fetchReviewBottlenecks(projectId, signal),
        fetchRiskTrends(projectId, signal),
      ]);
      setSummary(sum);
      setRisks(riskList.items);
      setCorrelations(corr);
      setAnalytics(ana);
      setBottlenecks(bot);
      setTrends(tr);
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return;
      if (err instanceof ApiHttpError) {
        if (err.statusCode === 401) {
          setUnauthenticated(true);
          return;
        }
        if (err.statusCode === 403) {
          setPermissionDenied(true);
          return;
        }
      }
      setError(err instanceof Error ? err.message : 'Failed to load risk intelligence.');
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    const controller = new AbortController();
    void loadAll(controller.signal);
    return () => controller.abort();
  }, [loadAll, projectId, currentUser]);

  async function handleAssessAndCorrelate() {
    if (!window.confirm('Re-assess project validation findings and recompute cross-document correlations?')) {
      return;
    }
    setMutating(true);
    setError(null);
    try {
      await assessProjectRisks(projectId);
      await correlateProjectRisks(projectId);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Assessment failed.');
    } finally {
      setMutating(false);
    }
  }

  async function handleOverride(risk: ProjectRiskItem) {
    const nextPriority = window.prompt(
      `Enter new operational priority for "${risk.title}" (CRITICAL, HIGH, MODERATE, LOW):`,
      risk.effective_priority,
    );
    if (!nextPriority) return;
    const justification = window.prompt('Provide mandatory engineering justification for priority override:');
    if (!justification || justification.trim().length < 3) return;
    setMutating(true);
    setError(null);
    try {
      await overrideRiskPriority(risk.id, nextPriority.trim().toUpperCase(), risk.version, justification.trim());
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Priority override failed.');
    } finally {
      setMutating(false);
    }
  }

  async function handleResolve(risk: ProjectRiskItem) {
    if (!window.confirm(`Mark risk "${risk.title}" as RESOLVED? Ensure supporting evidence is verified.`)) {
      return;
    }
    setMutating(true);
    setError(null);
    try {
      await executeRiskAction(risk.id, 'RESOLVE', risk.version, 'Resolved by reviewing engineer.');
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Risk resolution failed.');
    } finally {
      setMutating(false);
    }
  }

  if (projectId === 'default') {
    return (
      <EmptyState
        icon={<ShieldAlert className="h-5 w-5" />}
        title="No DPR project selected"
        description="Select or create a DPR project in your guest workspace to inspect risk intelligence, analytics, and executive reports."
        action={
          <Link to="/projects/new">
            <Button variant="primary" size="sm" leftIcon={<FolderPlus className="h-3.5 w-3.5" />}>
              Create DPR Project
            </Button>
          </Link>
        }
      />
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
    return <LoadingState label="Loading Phase J engineering risk intelligence..." />;
  }

  if (unauthenticated) {
    return (
      <div className="rounded-lg border border-amber-200 bg-amber-50 p-6">
        <h2 className="text-base font-semibold text-amber-900">Authentication required</h2>
        <p className="mt-1 text-sm text-amber-800">
          Your session is missing or expired. Sign in to inspect risk intelligence for this project.
        </p>
        <div className="mt-3">
          <Link
            to="/login"
            state={{ from: location.pathname }}
            className="inline-flex items-center rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
          >
            Sign in
          </Link>
        </div>
      </div>
    );
  }

  if (permissionDenied) {
    return (
      <ErrorState
        title="Access denied"
        message="Your account does not have permission to view risk intelligence for this project."
      />
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Risk Intelligence & Executive Analytics"
        description="Provisional operational risk register, cross-document correlation, workflow bottlenecks, and exportable reports."
      />

      {summary && (
        <div
          role="note"
          className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div>
            <strong>Provisional Triage Model ({summary.risk_model_version}):</strong>{' '}
            {summary.disclaimer}
          </div>
        </div>
      )}

      {error && (
        <ErrorState title="Operation error" message={error} onRetry={() => void loadAll()} />
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => void handleAssessAndCorrelate()} disabled={mutating}>
          <RefreshCw className="mr-1.5 h-4 w-4" aria-hidden="true" />
          {mutating ? 'Processing...' : 'Assess & Correlate Risks'}
        </Button>
        <Button variant="secondary" onClick={() => void downloadRiskRegisterReport(projectId, 'json')}>
          <Download className="mr-1.5 h-4 w-4" aria-hidden="true" />
          Export JSON
        </Button>
        <Button variant="secondary" onClick={() => void downloadRiskRegisterReport(projectId, 'xlsx')}>
          <Download className="mr-1.5 h-4 w-4" aria-hidden="true" />
          Export XLSX
        </Button>
        <Button variant="secondary" onClick={() => void downloadRiskRegisterReport(projectId, 'pdf')}>
          <Download className="mr-1.5 h-4 w-4" aria-hidden="true" />
          Export PDF
        </Button>
      </div>

      {summary && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard label="Total Project Risks" value={summary.total_risks} />
          <StatCard label="High / Critical Unresolved" value={summary.high_priority_unresolved_count} />
          <StatCard label="Correlation Groups" value={summary.correlation_group_count} />
          <StatCard label="Low-Confidence Findings" value={summary.low_confidence_finding_count} />
        </div>
      )}

      <section aria-labelledby="risk-register-heading" className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 id="risk-register-heading" className="mb-3 text-base font-semibold text-slate-900">
          Project Risk Register
        </h2>
        {risks.length === 0 ? (
          <EmptyState
            title="No project risks assessed yet"
            description="Run 'Assess & Correlate Risks' after document validation to populate the project risk register."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                <tr>
                  <th className="px-3 py-2">Title</th>
                  <th className="px-3 py-2">Effective Priority</th>
                  <th className="px-3 py-2">System Score</th>
                  <th className="px-3 py-2">Confidence</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {risks.map((risk) => (
                  <tr key={risk.id}>
                    <td className="px-3 py-2 font-medium text-slate-900">{risk.title}</td>
                    <td className="px-3 py-2">
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-800">
                        {risk.effective_priority}
                      </span>
                      {risk.human_priority_override && (
                        <span className="ml-1 text-[11px] text-slate-500">(override)</span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-slate-700">
                      {risk.system_score !== null ? `${risk.system_score.toFixed(1)}/100` : 'UNASSESSED'}
                    </td>
                    <td className="px-3 py-2 text-slate-700">
                      {risk.evidence_confidence !== null ? risk.evidence_confidence.toFixed(2) : 'Unknown'}
                    </td>
                    <td className="px-3 py-2 text-slate-700">{risk.status}</td>
                    <td className="px-3 py-2">
                      <div className="flex flex-wrap gap-1.5">
                        <Button variant="secondary" size="sm" onClick={() => void handleOverride(risk)} disabled={mutating}>
                          Override
                        </Button>
                        {risk.status !== 'RESOLVED' && risk.status !== 'CLOSED' && (
                          <Button variant="secondary" size="sm" onClick={() => void handleResolve(risk)} disabled={mutating}>
                            Resolve
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <section aria-labelledby="correlations-heading" className="rounded-xl border border-slate-200 bg-white p-4">
          <h2 id="correlations-heading" className="mb-2 text-base font-semibold text-slate-900">
            Cross-Document Risk Correlations ({correlations.length})
          </h2>
          {correlations.length === 0 ? (
            <p className="text-sm text-slate-500">No correlation groups computed yet.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {correlations.slice(0, 10).map((g) => (
                <li key={g.id} className="rounded border border-slate-100 bg-slate-50 p-2.5">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-800">
                    <span>{g.match_classification}</span>
                    <span>{g.source_document_ids.length} doc(s)</span>
                  </div>
                  <p className="mt-1 text-xs text-slate-600">{g.matching_rationale}</p>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section aria-labelledby="analytics-heading" className="rounded-xl border border-slate-200 bg-white p-4">
          <h2 id="analytics-heading" className="mb-2 flex items-center gap-1.5 text-base font-semibold text-slate-900">
            <ShieldAlert className="h-4 w-4 text-slate-700" aria-hidden="true" />
            Review Analytics & Bottlenecks
          </h2>
          {analytics && (
            <div className="mb-3 grid grid-cols-2 gap-2 text-xs text-slate-700">
              <div>Total Reviews: <strong>{analytics.total_reviews}</strong></div>
              <div>Unassigned Open: <strong>{analytics.unassigned_reviews}</strong></div>
              <div>Avg Resolution ({analytics.time_unit}): <strong>{analytics.avg_time_to_resolution_hours ?? 'N/A'}</strong></div>
              <div>Trend Events: <strong>{trends?.total_events ?? 0}</strong></div>
            </div>
          )}
          {bottlenecks && bottlenecks.items.length > 0 ? (
            <ul className="space-y-1.5 text-xs">
              {bottlenecks.items.slice(0, 8).map((b, idx) => (
                <li key={`${b.review_id}-${idx}`} className="rounded border border-amber-100 bg-amber-50 px-2.5 py-1.5 text-amber-900">
                  <strong>{b.bottleneck_type}:</strong> {b.detail}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-slate-500">No active workflow bottlenecks detected.</p>
          )}
        </section>
      </div>
    </div>
  );
}
