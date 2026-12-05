import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowUpDown, FolderKanban, FolderPlus } from 'lucide-react';
import { Link } from 'react-router-dom';
import { PageHeader } from '../components/PageHeader';
import {
  Button,
  DataTable,
  EmptyState,
  ErrorState,
  FilterBar,
  LoadingState,
  StatusBadge,
  type DataTableColumn,
} from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';
import { PendingBackendEndpointError } from '../services/api';
import {
  listProjects,
  PROJECTS_API_AVAILABLE,
} from '../services/projectService';
import {
  PROJECT_STATUS_LABELS,
  type ProjectStatus,
  type ProjectSummary,
} from '../types/project';

type SortOption = 'created_desc' | 'created_asc' | 'name_asc' | 'name_desc';

function statusTone(status: ProjectStatus) {
  if (status === 'approved') return 'completed' as const;
  if (status === 'returned_for_revision') return 'warning' as const;
  if (status === 'ingesting' || status === 'under_review') {
    return 'processing' as const;
  }
  return 'pending' as const;
}

export function ProjectsPage() {
  const { backendOnline, currentUser, isAuthLoading, authError, retryGuestSession } = useDprSession();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | ProjectStatus>('all');
  const [sortBy, setSortBy] = useState<SortOption>('created_desc');

  const projectsQuery = useQuery({
    queryKey: ['projects', currentUser?.id ?? 'anon'],
    queryFn: ({ signal }) => listProjects(signal),
    retry: false,
    enabled:
      PROJECTS_API_AVAILABLE &&
      Boolean(currentUser) &&
      backendOnline === true,
  });

  const filteredAndSorted = useMemo(() => {
    const items = projectsQuery.data ?? [];
    const term = search.trim().toLowerCase();

    const filtered = items.filter((project) => {
      const matchesSearch =
        !term ||
        project.name.toLowerCase().includes(term) ||
        project.nh_number.toLowerCase().includes(term) ||
        project.state.toLowerCase().includes(term) ||
        project.consultant_name.toLowerCase().includes(term);

      const matchesStatus =
        statusFilter === 'all' || project.status === statusFilter;

      return matchesSearch && matchesStatus;
    });

    return [...filtered].sort((a, b) => {
      if (sortBy === 'name_asc') return a.name.localeCompare(b.name);
      if (sortBy === 'name_desc') return b.name.localeCompare(a.name);
      if (sortBy === 'created_asc') {
        return (
          new Date(a.created_at).getTime() - new Date(b.created_at).getTime()
        );
      }
      return (
        new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      );
    });
  }, [projectsQuery.data, search, statusFilter, sortBy]);

  const isPendingEndpoint =
    !PROJECTS_API_AVAILABLE ||
    projectsQuery.error instanceof PendingBackendEndpointError;

  const columns: DataTableColumn<ProjectSummary>[] = [
    {
      key: 'name',
      header: 'Project Name',
      render: (project) => (
        <div>
          <p className="font-medium text-slate-900">{project.name}</p>
          <p className="text-xs text-slate-500">{project.consultant_name}</p>
        </div>
      ),
    },
    {
      key: 'nh',
      header: 'NH Corridor',
      render: (project) => (
        <span className="text-slate-700">
          {project.nh_number} &middot; {project.state}
        </span>
      ),
    },
    {
      key: 'length',
      header: 'Length',
      render: (project) => (
        <span className="font-mono text-xs text-slate-700">
          {project.corridor_length_km} km
        </span>
      ),
    },
    {
      key: 'mode',
      header: 'Mode',
      render: (project) => (
        <span className="text-xs font-medium text-slate-700">
          {project.project_mode}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Appraisal Status',
      render: (project) => (
        <StatusBadge
          tone={statusTone(project.status)}
          label={PROJECT_STATUS_LABELS[project.status]}
        />
      ),
    },
    {
      key: 'docs',
      header: 'Docs',
      render: (project) => (
        <span className="text-slate-700">{project.document_count}</span>
      ),
    },
    {
      key: 'created',
      header: 'Created',
      render: (project) => (
        <span className="text-xs text-slate-500">
          {new Date(project.created_at).toLocaleDateString()}
        </span>
      ),
    },
    {
      key: 'action',
      header: 'Action',
      align: 'right',
      render: (project) => (
        <Link
          to={`/projects/${project.project_id}`}
          className="text-xs font-medium text-blue-600 hover:underline"
        >
          Open Workspace
        </Link>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="DPR Projects"
        description="Search, filter, and manage highway Detailed Project Report submissions and appraisal workspaces."
        badgeLabel={
          PROJECTS_API_AVAILABLE && projectsQuery.isSuccess
            ? 'Live Integration'
            : 'Pending Backend API'
        }
        badgeTone={
          PROJECTS_API_AVAILABLE && projectsQuery.isSuccess ? 'live' : 'pending'
        }
        actions={
          <Link to="/projects/new">
            <Button
              variant="primary"
              size="sm"
              leftIcon={<FolderPlus className="h-3.5 w-3.5" />}
            >
              New DPR Project
            </Button>
          </Link>
        }
      />

      <FilterBar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search by project name, NH number, state, or consultant..."
        showReset={Boolean(
          search || statusFilter !== 'all' || sortBy !== 'created_desc',
        )}
        onReset={() => {
          setSearch('');
          setStatusFilter('all');
          setSortBy('created_desc');
        }}
      >
        <select
          aria-label="Filter by appraisal status"
          value={statusFilter}
          onChange={(e) =>
            setStatusFilter(e.target.value as 'all' | ProjectStatus)
          }
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
        >
          <option value="all">All Appraisal Statuses</option>
          {(Object.keys(PROJECT_STATUS_LABELS) as ProjectStatus[]).map(
            (statusKey) => (
              <option key={statusKey} value={statusKey}>
                {PROJECT_STATUS_LABELS[statusKey]}
              </option>
            ),
          )}
        </select>

        <div className="flex items-center gap-1.5">
          <ArrowUpDown className="h-3.5 w-3.5 text-slate-400" />
          <select
            aria-label="Sort projects"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortOption)}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
          >
            <option value="created_desc">Newest First</option>
            <option value="created_asc">Oldest First</option>
            <option value="name_asc">Project Name (A–Z)</option>
            <option value="name_desc">Project Name (Z–A)</option>
          </select>
        </div>
      </FilterBar>

      {!PROJECTS_API_AVAILABLE ? (
        <ErrorState
          title="DPR Project Registry — Backend Endpoints Not Implemented"
          message="Verified that GET /api/v1/projects and POST /api/v1/projects do not exist in the backend yet. Requests are suppressed to avoid failing calls until the backend team deploys project persistence."
          isPendingBackend
          requiredEndpoints={[
            'GET /api/v1/projects',
            'POST /api/v1/projects',
            'GET /api/v1/projects/{project_id}',
          ]}
        />
      ) : isAuthLoading || (!currentUser && backendOnline === true && !authError) ? (
        <LoadingState label="Initializing guest workspace..." />
      ) : !currentUser ? (
        <EmptyState
          icon={<FolderKanban className="h-5 w-5" />}
          title="Guest workspace unavailable"
          description={
            authError ||
            'Unable to initialize your isolated guest workspace to load persisted DPR projects.'
          }
          action={
            <Button variant="primary" size="sm" onClick={retryGuestSession}>
              Retry Workspace
            </Button>
          }
        />
      ) : projectsQuery.isLoading ? (
        <LoadingState label="Loading DPR project portfolio..." />
      ) : projectsQuery.isSuccess ? (
        <DataTable
          columns={columns}
          data={filteredAndSorted}
          keyExtractor={(row) => row.project_id}
          emptyState={
            <EmptyState
              icon={<FolderKanban className="h-5 w-5" />}
              title="No DPR projects found"
              description="No DPR projects match your search or status filter criteria."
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
        <ErrorState
          title={
            isPendingEndpoint
              ? 'DPR Project Portfolio — Pending Backend API'
              : 'Unable to Load DPR Projects'
          }
          message={
            projectsQuery.error instanceof Error
              ? projectsQuery.error.message
              : 'Project listing failed.'
          }
          isPendingBackend={isPendingEndpoint || backendOnline === false}
          requiredEndpoints={[
            'GET /api/v1/projects',
            'POST /api/v1/projects',
            'GET /api/v1/projects/{project_id}',
          ]}
          onRetry={() => void projectsQuery.refetch()}
        />
      )}
    </div>
  );
}
