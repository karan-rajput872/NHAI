import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  ClipboardCheck,
  FileText,
  FileUp,
  FolderKanban,
  FolderPlus,
  Layers,
  ShieldAlert,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { PageHeader } from '../components/PageHeader';
import {
  Button,
  DataTable,
  EmptyState,
  LoadingState,
  SectionHeader,
  StatCard,
  StatusBadge,
  type DataTableColumn,
} from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';
import {
  listProjects,
  PROJECTS_API_AVAILABLE,
} from '../services/projectService';
import {
  PROJECT_STATUS_LABELS,
  type ProjectStatus,
  type ProjectSummary,
} from '../types/project';

const STATUS_BUCKETS: ProjectStatus[] = [
  'draft',
  'ingesting',
  'under_review',
  'approved',
  'conditionally_approved',
  'returned_for_revision',
];

function statusTone(status: ProjectStatus) {
  if (status === 'approved') return 'completed' as const;
  if (status === 'returned_for_revision') return 'warning' as const;
  if (status === 'ingesting' || status === 'under_review') {
    return 'processing' as const;
  }
  return 'pending' as const;
}

export function OverviewPage() {
  const {
    backendOnline,
    apiStatusState,
    healthError,
    currentUser,
    activeProjectId,
    processedDocs,
  } = useDprSession();

  const projectsQuery = useQuery({
    queryKey: ['projects', currentUser?.id ?? 'anon'],
    queryFn: ({ signal }) => listProjects(signal),
    retry: false,
    enabled: PROJECTS_API_AVAILABLE && Boolean(currentUser) && backendOnline === true,
  });

  const projects = projectsQuery.data ?? [];
  const totalPersistedDocs = projects.reduce(
    (sum, proj) => sum + (proj.document_count ?? 0),
    0,
  );
  const totalPagesProcessed = processedDocs.reduce(
    (sum, doc) => sum + doc.page_count,
    0,
  );

  const projectBase = `/projects/${activeProjectId}`;
  const contextLabel =
    activeProjectId === 'default'
      ? currentUser
        ? 'All Persisted DPR Projects'
        : 'Sign in required for persisted project workspace'
      : `Project: ${activeProjectId}`;

  const projectColumns: DataTableColumn<ProjectSummary>[] = [
    {
      key: 'name',
      header: 'Project',
      render: (p) => (
        <div>
          <p className="font-medium text-slate-900">{p.name}</p>
          <p className="text-xs text-slate-500">{p.consultant_name}</p>
        </div>
      ),
    },
    {
      key: 'nh',
      header: 'Corridor',
      render: (p) => (
        <span className="text-slate-700">
          {p.nh_number} &middot; {p.state}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Appraisal Status',
      render: (p) => (
        <StatusBadge
          tone={statusTone(p.status)}
          label={PROJECT_STATUS_LABELS[p.status]}
        />
      ),
    },
    {
      key: 'action',
      header: 'Workspace',
      align: 'right',
      render: (p) => (
        <Link
          to={`/projects/${p.project_id}`}
          className="text-xs font-medium text-blue-600 hover:underline"
        >
          Open
        </Link>
      ),
    },
  ];

  const statusCounts = STATUS_BUCKETS.reduce<Record<ProjectStatus, number>>(
    (acc, status) => {
      acc[status] = projects.filter((p) => p.status === status).length;
      return acc;
    },
    {
      draft: 0,
      ingesting: 0,
      under_review: 0,
      approved: 0,
      conditionally_approved: 0,
      returned_for_revision: 0,
    },
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Welcome to DPR SENTRY"
        description={`NHAI Engineering Appraisal Overview · Active context: ${contextLabel}`}
        badgeLabel={backendOnline ? 'Health API Live' : 'Backend Check'}
        badgeTone={backendOnline ? 'live' : 'pending'}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Link to="/projects/new">
              <Button
                variant="primary"
                size="sm"
                leftIcon={<FolderPlus className="h-3.5 w-3.5" />}
              >
                Create DPR Project
              </Button>
            </Link>
            <Link to="/projects">
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<FolderKanban className="h-3.5 w-3.5" />}
              >
                View All Projects
              </Button>
            </Link>
            <Link to={`${projectBase}/documents`}>
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<FileUp className="h-3.5 w-3.5" />}
              >
                Upload Documents
              </Button>
            </Link>
          </div>
        }
      />

      {!currentUser && apiStatusState === 'healthy' && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-900">
          <div>
            <strong>Backend Connected ({contextLabel}):</strong> Sign in to
            create projects, persist uploaded DPRs, and run engineering
            validations.
          </div>
          <Link
            to="/login"
            className="rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
          >
            Sign in
          </Link>
        </div>
      )}

      {healthError && apiStatusState !== 'healthy' && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          <strong>API Status ({apiStatusState}):</strong> {healthError}
        </div>
      )}

      {/* KPI Cards */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Total DPR Projects"
          icon={<FolderKanban className="h-4 w-4" />}
          value={currentUser ? projects.length : '—'}
          hint={
            currentUser
              ? 'Persisted in backend database'
              : 'Sign in required to load projects'
          }
          badge={
            currentUser ? (
              <StatusBadge tone="live" label="Persisted" />
            ) : (
              <StatusBadge tone="warning" label="Auth Required" />
            )
          }
        />

        <StatCard
          label="Total Documents"
          icon={<FileText className="h-4 w-4" />}
          value={currentUser ? totalPersistedDocs : processedDocs.length}
          hint={
            currentUser
              ? 'Associated with persisted projects'
              : 'Session preview only until signed in'
          }
          badge={
            <StatusBadge
              tone={currentUser ? 'live' : 'warning'}
              label={currentUser ? 'Persisted' : 'Session'}
            />
          }
        />

        <StatCard
          label="Processed Pages"
          icon={<Layers className="h-4 w-4" />}
          value={totalPagesProcessed}
          hint="Extracted via PyMuPDF endpoint"
          badge={<StatusBadge tone="live" label="Live" />}
        />

        <StatCard
          label="Validation & Risk Console"
          icon={<ShieldAlert className="h-4 w-4" />}
          value={activeProjectId !== 'default' ? 'Ready' : 'Select Project'}
          hint="Select a project to inspect findings & risks"
          badge={<StatusBadge tone="live" label="Available" />}
        />
      </section>

      {/* Recent DPR Projects + Appraisal Status Distribution */}
      <div className="grid gap-6 lg:grid-cols-12">
        <section className="space-y-3 lg:col-span-8">
          <SectionHeader
            title="Recent DPR Projects"
            description="Latest highway DPR submissions registered for appraisal."
            actions={
              <Link
                to="/projects"
                className="text-xs font-medium text-blue-600 hover:underline"
              >
                View All &rarr;
              </Link>
            }
          />

          {PROJECTS_API_AVAILABLE && projectsQuery.isLoading ? (
            <LoadingState label="Loading recent DPR projects..." />
          ) : PROJECTS_API_AVAILABLE && projectsQuery.isSuccess ? (
            <DataTable
              columns={projectColumns}
              data={projects.slice(0, 5)}
              keyExtractor={(p) => p.project_id}
              emptyState={
                <EmptyState
                  icon={<FolderKanban className="h-5 w-5" />}
                  title="No DPR projects created yet"
                  description="Register a DPR project to organize volumes and run validation checks."
                  action={
                    <Link to="/projects/new">
                      <Button variant="primary" size="sm">
                        Create DPR Project
                      </Button>
                    </Link>
                  }
                />
              }
            />
          ) : (
            <EmptyState
              icon={<FolderKanban className="h-5 w-5" />}
              title="Project Registry Unavailable (Pending Backend API)"
              description="GET /api/v1/projects is not yet implemented on the backend. No fabricated project records are shown."
              action={
                <Link to="/projects/new">
                  <Button variant="secondary" size="sm">
                    Inspect Project Form
                  </Button>
                </Link>
              }
            />
          )}
        </section>

        <section className="space-y-3 lg:col-span-4">
          <SectionHeader
            title="Appraisal Status Distribution"
            description="Portfolio breakdown by review stage."
          />

          <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs">
            <ul className="divide-y divide-slate-100 text-sm">
              {STATUS_BUCKETS.map((status) => (
                <li
                  key={status}
                  className="flex items-center justify-between py-2.5 first:pt-0 last:pb-0"
                >
                  <StatusBadge
                    tone={statusTone(status)}
                    label={PROJECT_STATUS_LABELS[status]}
                  />
                  <span className="font-mono text-xs font-semibold text-slate-700">
                    {PROJECTS_API_AVAILABLE ? statusCounts[status] : '—'}
                  </span>
                </li>
              ))}
            </ul>
            {!PROJECTS_API_AVAILABLE && (
              <p className="mt-3 border-t border-slate-100 pt-2.5 text-[11px] text-slate-500">
                Counts populate automatically once{' '}
                <code className="font-mono">GET /api/v1/projects</code> is
                deployed.
              </p>
            )}
          </div>
        </section>
      </div>

      {/* Recent Processing Activity + Recent Validation Findings */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-3">
          <SectionHeader
            title="Recent Processing Activity"
            description="Documents processed via POST /api/v1/documents/process in this session."
            actions={
              <Link
                to={`${projectBase}/documents`}
                className="text-xs font-medium text-blue-600 hover:underline"
              >
                Upload Documents &rarr;
              </Link>
            }
          />

          {processedDocs.length === 0 ? (
            <EmptyState
              icon={<Activity className="h-5 w-5" />}
              title="No processing activity in this session"
              description="Upload a digital DPR PDF to extract page-level text and inspect processing metrics."
              action={
                <Link to={`${projectBase}/documents`}>
                  <Button
                    variant="primary"
                    size="sm"
                    leftIcon={<FileUp className="h-3.5 w-3.5" />}
                  >
                    Upload Documents
                  </Button>
                </Link>
              }
            />
          ) : (
            <div className="rounded-lg border border-slate-200 bg-white shadow-xs">
              <ul className="divide-y divide-slate-200">
                {processedDocs.slice(0, 5).map((doc) => (
                  <li
                    key={`${doc.document_name}-${doc.processed_at}`}
                    className="flex items-center justify-between gap-3 px-4 py-3 text-sm"
                  >
                    <div className="min-w-0">
                      <p className="truncate font-medium text-slate-900">
                        {doc.document_name}
                      </p>
                      <p className="text-xs text-slate-500">
                        {doc.page_count} page(s) &middot;{' '}
                        {doc.total_characters.toLocaleString()} chars
                      </p>
                    </div>
                    <StatusBadge tone="completed" label="Extracted" />
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>

        <section className="space-y-3">
          <SectionHeader
            title="Recent Validation Findings"
            description="Latest rule discrepancies flagged by the validation engine."
            actions={
              <Link
                to={`${projectBase}/findings`}
                className="text-xs font-medium text-blue-600 hover:underline"
              >
                Findings Workbench &rarr;
              </Link>
            }
          />

          <EmptyState
            icon={<ClipboardCheck className="h-5 w-5" />}
            title="No Validation Findings Available"
            description="Validation rule evaluation (GET /api/v1/projects/{id}/findings) is not yet implemented on the backend. No simulated findings are displayed."
          />
        </section>
      </div>
    </div>
  );
}
