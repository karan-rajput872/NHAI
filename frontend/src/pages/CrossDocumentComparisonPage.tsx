import { GitCompare } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { PageHeader } from '../components/PageHeader';
import { EmptyState, ErrorState } from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';

export function CrossDocumentComparisonPage() {
  const { id } = useParams<{ id?: string }>();
  const projectId = id || 'default';
  const { backendOnline } = useDprSession();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cross-Document Comparison"
        description="Reconcile corridor length, chainages, pavement thickness, structures, and cost totals across DPR volumes."
        badgeLabel="Pending Backend API"
        badgeTone="pending"
      />

      <EmptyState
        icon={<GitCompare className="h-5 w-5" />}
        title="No Cross-Document Comparison Data Available"
        description="Reconciling Executive Summary, Technical Schedules, BOQ, and Drawings requires multi-document persistence and extraction rules on the backend."
        action={
          <Link
            to={`/projects/${projectId}/documents`}
            className="text-xs font-medium text-blue-600 hover:underline"
          >
            Return to Document Upload &rarr;
          </Link>
        }
      />

      <ErrorState
        title="Cross-Document Consistency Matrix — Pending Backend API"
        message="Backend extraction and cross-document validation endpoints are not yet implemented."
        isPendingBackend={backendOnline !== false}
        requiredEndpoints={[
          'GET /api/v1/projects/{project_id}/extraction',
          'GET /api/v1/projects/{project_id}/findings?category=cross_document',
        ]}
      />
    </div>
  );
}
