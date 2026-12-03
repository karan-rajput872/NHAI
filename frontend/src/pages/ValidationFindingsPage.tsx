import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ClipboardCheck } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { PageHeader } from '../components/PageHeader';
import {
  DataTable,
  EmptyState,
  ErrorState,
  FilterBar,
  LoadingState,
  SeverityBadge,
  StatusBadge,
  type DataTableColumn,
} from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';
import {
  fetchProjectFindings,
  PendingBackendEndpointError,
} from '../services/api';
import { PROJECTS_API_AVAILABLE } from '../services/projectService';
import type { ValidationFinding, ValidationSeverity } from '../types/dpr';

const SEVERITY_BUCKETS: Array<{
  key: ValidationSeverity;
  label: string;
  style: string;
}> = [
  {
    key: 'critical',
    label: 'Critical',
    style: 'border-rose-200 bg-rose-50 text-rose-800',
  },
  {
    key: 'high',
    label: 'High',
    style: 'border-orange-200 bg-orange-50 text-orange-800',
  },
  {
    key: 'medium',
    label: 'Medium',
    style: 'border-amber-200 bg-amber-50 text-amber-800',
  },
  {
    key: 'low',
    label: 'Low',
    style: 'border-sky-200 bg-sky-50 text-sky-800',
  },
];

export function ValidationFindingsPage() {
  const { id } = useParams<{ id?: string }>();
  const projectId = id || 'default';
  const [search, setSearch] = useState('');
  const [severity, setSeverity] = useState('');
  const [category, setCategory] = useState('');
  const { backendOnline } = useDprSession();

  const findingsQuery = useQuery({
    queryKey: ['project-findings', projectId, severity, category],
    queryFn: ({ signal }) =>
      fetchProjectFindings(
        projectId,
        {
          severity: severity || undefined,
          category: category || undefined,
        },
        signal,
      ),
    retry: false,
    enabled:
      PROJECTS_API_AVAILABLE &&
      projectId !== 'default' &&
      backendOnline !== false,
  });

  const isPendingEndpoint =
    findingsQuery.error instanceof PendingBackendEndpointError;

  const summary = findingsQuery.data?.summary;

  const filteredFindings = (findingsQuery.data?.findings ?? []).filter(
    (item) =>
      !search.trim() ||
      item.title.toLowerCase().includes(search.toLowerCase()) ||
      item.rule_code.toLowerCase().includes(search.toLowerCase()),
  );

  const columns: DataTableColumn<ValidationFinding>[] = [
    {
      key: 'severity',
      header: 'Severity',
      render: (f) => <SeverityBadge severity={f.severity} />,
    },
    {
      key: 'title',
      header: 'Finding',
      render: (f) => (
        <div>
          <p className="font-medium text-slate-900">{f.title}</p>
          <p className="text-xs text-slate-500">{f.rule_code}</p>
        </div>
      ),
    },
    {
      key: 'category',
      header: 'Category',
      render: (f) => (
        <span className="text-xs text-slate-700">{f.category}</span>
      ),
    },
    {
      key: 'status',
      header: 'Review Status',
      render: (f) => <StatusBadge tone="pending" label={f.review_status} />,
    },
    {
      key: 'evidence',
      header: 'Evidence',
      align: 'right',
      render: (f) => (
        <Link
          to={`/projects/${projectId}/evidence/${f.finding_id}`}
          className="text-xs font-medium text-blue-600 hover:underline"
        >
          Inspect ({f.evidence.length})
        </Link>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Validation Findings"
        description="Automated completeness, BOQ arithmetic, technical schedule, and IRC/MoRTH compliance findings."
        badgeLabel={
          findingsQuery.isSuccess ? 'Live Integration' : 'Pending Backend API'
        }
        badgeTone={findingsQuery.isSuccess ? 'live' : 'pending'}
      />

      <section className="grid gap-3 sm:grid-cols-4">
        {SEVERITY_BUCKETS.map((bucket) => (
          <div
            key={bucket.key}
            className={`rounded-lg border p-4 ${bucket.style}`}
          >
            <p className="text-xs font-semibold uppercase tracking-wider">
              {bucket.label}
            </p>
            <p className="mt-1.5 text-xl font-semibold">
              {summary ? summary[bucket.key] : '—'}
            </p>
          </div>
        ))}
      </section>

      <FilterBar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search by rule code or finding title..."
        showReset={Boolean(search || severity || category)}
        onReset={() => {
          setSearch('');
          setSeverity('');
          setCategory('');
        }}
      >
        <select
          aria-label="Filter by severity"
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
        >
          <option value="">All Severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>

        <select
          aria-label="Filter by category"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
        >
          <option value="">All Categories</option>
          <option value="completeness">Completeness</option>
          <option value="cross_document">Cross-Document</option>
          <option value="boq_arithmetic">BOQ Arithmetic</option>
          <option value="schedule_integrity">Schedule Integrity</option>
          <option value="irc_morth_compliance">IRC/MoRTH Compliance</option>
        </select>
      </FilterBar>

      {!PROJECTS_API_AVAILABLE || projectId === 'default' ? (
        <EmptyState
          icon={<ClipboardCheck className="h-5 w-5" />}
          title="Validation Engine — Pending Backend Implementation"
          description="No fabricated validation findings are displayed. Once backend validation rules (app/validation/) and project persistence are implemented, findings with severity levels and evidence links will populate here."
          action={
            <Link
              to={`/projects/${projectId}/documents`}
              className="text-xs font-medium text-blue-600 hover:underline"
            >
              Upload &amp; Inspect PDF Text &rarr;
            </Link>
          }
        />
      ) : findingsQuery.isLoading ? (
        <LoadingState label="Loading validation findings..." />
      ) : findingsQuery.isSuccess ? (
        <DataTable
          columns={columns}
          data={filteredFindings}
          keyExtractor={(f) => f.finding_id}
          emptyState={
            <EmptyState
              icon={<ClipboardCheck className="h-5 w-5" />}
              title="No validation findings"
              description="No findings match the selected filters."
            />
          }
        />
      ) : (
        <ErrorState
          title="Validation Findings — Pending Backend API"
          message={
            findingsQuery.error instanceof Error
              ? findingsQuery.error.message
              : 'Validation findings endpoint is not yet implemented.'
          }
          isPendingBackend={isPendingEndpoint || backendOnline === false}
          requiredEndpoints={[
            'POST /api/v1/projects/{project_id}/validate',
            'GET /api/v1/projects/{project_id}/findings?severity=&category=&status=',
          ]}
          onRetry={() => void findingsQuery.refetch()}
        />
      )}
    </div>
  );
}
