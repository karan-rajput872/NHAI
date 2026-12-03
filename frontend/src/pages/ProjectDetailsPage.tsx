import { useQuery } from '@tanstack/react-query';
import {
  CheckSquare,
  ClipboardCheck,
  Database,
  FileOutput,
  FileText,
  FileUp,
  GitCompare,
} from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { PageHeader } from '../components/PageHeader';
import {
  EmptyState,
  ErrorState,
  LoadingState,
  SectionHeader,
  StatCard,
  StatusBadge,
} from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';
import { PendingBackendEndpointError } from '../services/api';
import {
  getProjectById,
  PROJECTS_API_AVAILABLE,
} from '../services/projectService';
import { PROJECT_STATUS_LABELS } from '../types/project';

export function ProjectDetailsPage() {
  const { id } = useParams<{ id: string }>();
  const projectId = id || 'default';
  const { backendOnline, processedDocs } = useDprSession();

  const isSessionWorkspace = projectId === 'default';

  const projectQuery = useQuery({
    queryKey: ['project', projectId],
    queryFn: ({ signal }) => getProjectById(projectId, signal),
    retry: false,
    enabled:
      !isSessionWorkspace &&
      PROJECTS_API_AVAILABLE &&
      backendOnline !== false,
  });

  const isPendingEndpoint =
    !PROJECTS_API_AVAILABLE ||
    projectQuery.error instanceof PendingBackendEndpointError;

  const project = projectQuery.data;
  const totalSessionPages = processedDocs.reduce(
    (sum, doc) => sum + doc.page_count,
    0,
  );

  const moduleLinks = [
    {
      label: 'Project Documents',
      description: 'Upload DPR PDFs and inspect extracted page text',
      to: `/projects/${projectId}/documents`,
      icon: FileUp,
      live: true,
    },
    {
      label: 'Extraction Explorer',
      description: 'Review parsed highway parameters & BOQ tables',
      to: `/projects/${projectId}/extraction`,
      icon: Database,
    },
    {
      label: 'Validation Findings',
      description: 'Inspect rule checks & IRC/MoRTH observations',
      to: `/projects/${projectId}/findings`,
      icon: ClipboardCheck,
    },
    {
      label: 'Cross-Document Comparison',
      description: 'Reconcile discrepancies across DPR volumes',
      to: `/projects/${projectId}/comparison`,
      icon: GitCompare,
    },
    {
      label: 'Review & Approval',
      description: 'Submit reviewer dispositions and appraisal decision',
      to: `/projects/${projectId}/review`,
      icon: CheckSquare,
    },
    {
      label: 'Reports & Exports',
      description: 'Generate PDF, DOCX, XLSX, and JSON appraisal outputs',
      to: `/projects/${projectId}/reports`,
      icon: FileOutput,
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title={
          isSessionWorkspace
            ? 'Temporary Session Workspace'
            : project
              ? project.name
              : `Project: ${projectId}`
        }
        description={
          isSessionWorkspace
            ? 'Temporary in-memory browser workspace for PDF extraction. Persistent DPR projects require backend project APIs.'
            : 'Project overview, corridor metadata, appraisal status, document summary, and module navigation.'
        }
        badgeLabel={
          isSessionWorkspace
            ? 'Temporary Session (Not Persisted)'
            : projectQuery.isSuccess
              ? 'Live Integration'
              : 'Pending Backend API'
        }
        badgeTone={
          isSessionWorkspace
            ? 'warning'
            : projectQuery.isSuccess
              ? 'live'
              : 'pending'
        }
      />

      {/* Project Overview KPIs */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Appraisal Status"
          value={project ? PROJECT_STATUS_LABELS[project.status] : 'Pending API'}
          badge={
            <StatusBadge
              tone={project ? 'processing' : 'pending'}
              label={project ? project.project_mode : 'Unlinked'}
            />
          }
        />
        <StatCard
          label="NH Corridor & Length"
          value={
            project
              ? `${project.nh_number} (${project.corridor_length_km} km)`
              : '—'
          }
          hint={project ? project.state : 'Metadata pending backend'}
        />
        <StatCard
          label="Documents Summary"
          icon={<FileText className="h-4 w-4" />}
          value={
            project ? project.document_count : processedDocs.length
          }
          hint={
            project
              ? `${project.processed_pages_count} processed pages`
              : `${totalSessionPages} session pages extracted`
          }
        />
        <StatCard
          label="Compliance Score"
          value={
            project?.compliance_score != null
              ? `${project.compliance_score}%`
              : '—'
          }
          hint={
            project
              ? `${project.pending_findings_count} pending findings`
              : 'Validation pending backend'
          }
        />
      </section>

      {/* Project Metadata & Appraisal Status Summary */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-xs">
          <SectionHeader
            title="Project Metadata"
            description="Corridor and consultant details registered for this DPR."
          />
          <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
            <div>
              <dt className="text-xs text-slate-500">Project ID</dt>
              <dd className="font-mono text-xs font-medium text-slate-900">
                {project?.project_id ?? projectId}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">NH Number</dt>
              <dd className="font-medium text-slate-900">
                {project?.nh_number ?? '—'}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">State / Region</dt>
              <dd className="font-medium text-slate-900">
                {project?.state ?? '—'}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Implementation Mode</dt>
              <dd className="font-medium text-slate-900">
                {project?.project_mode ?? '—'}
              </dd>
            </div>
            <div className="col-span-2">
              <dt className="text-xs text-slate-500">DPR Consultant</dt>
              <dd className="font-medium text-slate-900">
                {project?.consultant_name ?? '—'}
              </dd>
            </div>
          </dl>
        </section>

        <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-xs">
          <SectionHeader
            title="Document & Appraisal Summary"
            description="Current ingestion and validation status for this workspace."
          />
          <div className="mt-4 space-y-3 text-sm">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
              <span className="text-slate-600">Appraisal Stage</span>
              <StatusBadge
                tone={project ? 'processing' : 'pending'}
                label={
                  project
                    ? PROJECT_STATUS_LABELS[project.status]
                    : 'Not Persisted'
                }
              />
            </div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
              <span className="text-slate-600">Session PDFs Extracted</span>
              <span className="font-semibold text-slate-900">
                {processedDocs.length} ({totalSessionPages} pages)
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Persisted Backend Volumes</span>
              <span className="font-semibold text-slate-900">
                {project ? project.document_count : 'Pending API'}
              </span>
            </div>
          </div>
        </section>
      </div>

      {/* Navigation to Project Sub-Modules */}
      <section className="space-y-3">
        <SectionHeader
          title="Project Appraisal Modules"
          description={`Navigate directly to modules scoped to ${projectId}.`}
        />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {moduleLinks.map((item) => {
            const Icon = item.icon;
            return (
              <Link
                key={item.to}
                to={item.to}
                className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4 shadow-xs transition-colors hover:border-blue-300 hover:bg-slate-50"
              >
                <div className="flex items-start gap-3">
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-2 text-slate-700">
                    <Icon className="h-4 w-4" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      {item.label}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-600">
                      {item.description}
                    </p>
                  </div>
                </div>
                <StatusBadge
                  tone={item.live ? 'live' : 'pending'}
                  label={item.live ? 'Live' : 'API'}
                />
              </Link>
            );
          })}
        </div>
      </section>

      {!isSessionWorkspace && !PROJECTS_API_AVAILABLE && (
        <ErrorState
          title="Project Workspace — Pending Backend API"
          message="GET /api/v1/projects/{project_id} is not yet implemented on the backend. Requests are suppressed until backend project endpoints are deployed."
          isPendingBackend
          requiredEndpoints={[
            'GET /api/v1/projects/{project_id}',
            'GET /api/v1/projects/{project_id}/documents',
          ]}
        />
      )}

      {!isSessionWorkspace &&
        PROJECTS_API_AVAILABLE &&
        projectQuery.isLoading && (
          <LoadingState label="Loading project details..." />
        )}

      {!isSessionWorkspace &&
        PROJECTS_API_AVAILABLE &&
        projectQuery.isError && (
          <ErrorState
            title="Project Metadata — Pending Backend API"
            message={
              projectQuery.error instanceof Error
                ? projectQuery.error.message
                : 'Project metadata endpoint is not yet implemented.'
            }
            isPendingBackend={isPendingEndpoint || backendOnline === false}
            requiredEndpoints={[
              'GET /api/v1/projects/{project_id}',
              'GET /api/v1/projects/{project_id}/documents',
            ]}
            onRetry={() => void projectQuery.refetch()}
          />
        )}

      {isSessionWorkspace && (
        <EmptyState
          title="Temporary Session Workspace (Not Persisted)"
          description="Uploaded PDFs in this workspace remain in browser session memory only and reset on reload. Persistent DPR project management (GET/POST /api/v1/projects) is not yet supported by the backend."
          action={
            <Link
              to="/projects/default/documents"
              className="text-xs font-medium text-blue-600 hover:underline"
            >
              Open Temporary Document Intake &rarr;
            </Link>
          }
        />
      )}
    </div>
  );
}
