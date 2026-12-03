import { CheckSquare } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { PageHeader } from '../components/PageHeader';
import { EmptyState, ErrorState } from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';

export function ReviewApprovalPage() {
  const { id } = useParams<{ id?: string }>();
  const projectId = id || 'default';
  const { backendOnline } = useDprSession();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Review & Approval"
        description="Record engineer dispositions on validation findings, capture technical remarks, and issue project appraisal decisions."
        badgeLabel="Pending Backend API"
        badgeTone="pending"
      />

      <EmptyState
        icon={<CheckSquare className="h-5 w-5" />}
        title="No Review Queue Available"
        description="Finding dispositions (Confirm, Dismiss, Resolve, Flag for Consultant) and formal appraisal sign-off require backend finding and decision persistence."
        action={
          <Link
            to={`/projects/${projectId}/findings`}
            className="text-xs font-medium text-blue-600 hover:underline"
          >
            View Validation Findings &rarr;
          </Link>
        }
      />

      <ErrorState
        title="Appraisal Review & Sign-Off — Pending Backend API"
        message="Stateful review endpoints are not yet available on the backend."
        isPendingBackend={backendOnline !== false}
        requiredEndpoints={[
          'PATCH /api/v1/findings/{finding_id}/review',
          'POST /api/v1/projects/{project_id}/decision',
        ]}
      />
    </div>
  );
}
