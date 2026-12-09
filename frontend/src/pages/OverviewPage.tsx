import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  FileText,
  FileUp,
  FolderKanban,
  FolderPlus,
  Layers,
  RefreshCw,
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
    recheckHealth,
    isCheckingHealth,
    currentUser,
    isAuthLoading,
    authError,
    retryGuestSession,
    activeProjectId,
    processedDocs,
  } = useDprSession();

  const projectsQuery = useQuery({
    queryKey: ['projects', currentUser?.id ?? 'anon'],
    queryFn: ({ signal }) => listProjects(signal),
    retry: false,
    enabled:
      PROJECTS_API_AVAILABLE && Boolean(currentUser) && backendOnline === true,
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
  const workspaceLabel =
    activeProjectId === 'default'
      ? 'Guest workspace'
      : `Project ${activeProjectId}`;

  const projectColumns: DataTableColumn<ProjectSummary>[] = [
    {
      key: 'name',
      header: 'Project',
      render: (p) => (
        <div className="min-w-0">
          <p className="truncate font-medium text-slate-900">{p.name}</p>
          <p className="truncate text-xs text-slate-500">{p.consultant_name}</p>
        </div>
      ),
    },
    {
      key: 'nh',
      header: 'Corridor',
      render: (p) => (
        <span className="text-xs text-slate-700">
          {p.nh_number} &middot; {p.state}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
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

  const hasLiveProjects = Boolean(currentUser) && projectsQuery.isSuccess;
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
    <div className="space-y-4">
      <PageHeader
        title="Appraisal Overview"
        description={`Active workspace: ${workspaceLabel}`}
        actions={
          <>
            <Link to="/projects/new">
              <Button
                variant="primary"
                size="sm"
                leftIcon={<FolderPlus className="h-3.5 w-3.5" />}
              >
                Create DPR Project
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
          </>
        }
      />

      {/* Four Compact KPI Cards */}
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard
          label="DPR Projects"
          icon={<FolderKanban className="h-3.5 w-3.5 text-slate-500" />}
          value={
            hasLiveProjects
              ? projects.length
              : currentUser && projectsQuery.isLoading
                ? '...'
                : currentUser && projectsQuery.isError
                  ? '!'
                  : '—'
          }
          hint={
            currentUser
              ? projectsQuery.isError
                ? 'Failed to load projects'
                : projectsQuery.isLoading
                  ? 'Loading projects...'
                  : 'Persisted workspaces'
              : authError
                ? 'Workspace unavailable'
                : 'Initializing workspace...'
          }
        />
        <StatCard
          label="Documents"
          icon={<FileText className="h-3.5 w-3.5 text-blue-600" />}
          value={hasLiveProjects ? totalPersistedDocs : processedDocs.length}
          hint={hasLiveProjects ? 'Project total' : 'Guest workspace'}
        />
        <StatCard
          label="Processed Pages"
          icon={<Layers className="h-3.5 w-3.5 text-emerald-600" />}
          value={totalPagesProcessed}
          hint="Extracted in session"
        />
        <StatCard
          label="Active Workspace"
          icon={<Activity className="h-3.5 w-3.5 text-slate-500" />}
          value={activeProjectId === 'default' ? 'Guest' : activeProjectId}
          hint={
            activeProjectId === 'default'
              ? 'Guest workspace'
              : 'Selected DPR project'
          }
        />
      </section>

      {/* Recent DPR Projects + Appraisal Status Summary */}
      <div className="grid gap-4 lg:grid-cols-12">
        <section className="space-y-2.5 lg:col-span-8">
          <SectionHeader
            title="Recent DPR Projects"
            actions={
              <Link
                to="/projects"
                className="text-xs font-medium text-blue-600 hover:underline"
              >
                View all &rarr;
              </Link>
            }
          />

          {backendOnline === false ? (
            <EmptyState
              icon={<FolderKanban className="h-5 w-5" />}
              title="Backend APIs unavailable"
              description="Connect to the FastAPI backend to load persisted DPR projects and appraisal status."
              action={
                <Button
                  variant="secondary"
                  size="sm"
                  loading={isCheckingHealth}
                  leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                  onClick={() => void recheckHealth()}
                >
                  Retry Connection
                </Button>
              }
            />
          ) : authError ? (
            <EmptyState
              icon={<FolderKanban className="h-5 w-5" />}
              title="Guest workspace unavailable"
              description={authError}
              action={
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                  onClick={retryGuestSession}
                >
                  Retry Workspace
                </Button>
              }
            />
          ) : isAuthLoading || !currentUser ? (
            <LoadingState label="Initializing guest workspace..." />
          ) : projectsQuery.isLoading ? (
            <LoadingState label="Loading recent DPR projects..." />
          ) : projectsQuery.isError ? (
            <EmptyState
              icon={<FolderKanban className="h-5 w-5" />}
              title="Unable to load DPR projects"
              description={
                projectsQuery.error instanceof Error
                  ? projectsQuery.error.message
                  : 'Project request failed.'
              }
              action={
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => void projectsQuery.refetch()}
                >
                  Retry
                </Button>
              }
            />
          ) : (
            <DataTable
              columns={projectColumns}
              data={projects.slice(0, 5)}
              keyExtractor={(p) => p.project_id}
              emptyState={
                <EmptyState
                  icon={<FolderKanban className="h-5 w-5" />}
                  title="No DPR projects yet"
                  description="Register a DPR project to organize volumes and run engineering validations."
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
          )}
        </section>

        <section className="space-y-2.5 lg:col-span-4">
          <SectionHeader title="Appraisal Status Summary" />
          <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-xs">
            <ul className="divide-y divide-slate-100 text-xs">
              {STATUS_BUCKETS.map((status) => (
                <li
                  key={status}
                  className="flex items-center justify-between py-2 first:pt-0 last:pb-0"
                >
                  <StatusBadge
                    tone={statusTone(status)}
                    label={PROJECT_STATUS_LABELS[status]}
                  />
                  <span className="font-mono font-semibold text-slate-700">
                    {hasLiveProjects ? statusCounts[status] : '—'}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </section>
      </div>

      {/* Processing Activity */}
      <section className="space-y-2.5">
        <SectionHeader
          title="Processing Activity"
          actions={
            <Link
              to={`${projectBase}/documents`}
              className="text-xs font-medium text-blue-600 hover:underline"
            >
              Open Document Upload &rarr;
            </Link>
          }
        />

        {processedDocs.length === 0 ? (
          <EmptyState
            icon={<Activity className="h-5 w-5" />}
            title="No documents processed in this session"
            description="Upload a digital DPR PDF to extract page text and review document metrics."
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
                  className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm"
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
    </div>
  );
}
