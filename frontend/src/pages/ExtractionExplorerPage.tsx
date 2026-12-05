import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  ArrowUpDown,
  Clock3,
  Database,
  FileText,
  FileUp,
  Layers,
  Play,
  RefreshCw,
} from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { EngineeringDomainNav } from '../components/extraction/EngineeringDomainNav';
import { ExtractionDetailPanel } from '../components/extraction/ExtractionDetailPanel';
import { ExtractionParameterTable } from '../components/extraction/ExtractionParameterTable';
import { ExtractionSupportedSchemaPanel } from '../components/extraction/ExtractionSupportedSchemaPanel';
import { PageHeader } from '../components/PageHeader';
import {
  Button,
  EmptyState,
  ErrorState,
  FilterBar,
  LoadingState,
  StatCard,
  StatusBadge,
} from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';
import { PendingBackendEndpointError } from '../services/api';
import {
  EXTRACTION_API_AVAILABLE,
  getProjectExtraction,
  runProjectExtraction,
} from '../services/extractionService';
import {
  ENGINEERING_DOMAIN_MAP,
  type EngineeringDomain,
  type ExtractedParameter,
  type ExtractionStatus,
} from '../types/extraction';

type SortOption = 'name_asc' | 'name_desc' | 'page_asc' | 'page_desc';

export function ExtractionExplorerPage() {
  const { id } = useParams<{ id?: string }>();
  const projectId = id || 'default';
  const { backendOnline, currentUser, managedDocs } = useDprSession();
  const [isExtracting, setIsExtracting] = useState(false);
  const [extractError, setExtractError] = useState<string | null>(null);

  const [selectedDomain, setSelectedDomain] = useState<
    'all' | EngineeringDomain
  >('all');
  const [search, setSearch] = useState('');
  const [sourceDocFilter, setSourceDocFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState<'all' | ExtractionStatus>(
    'all',
  );
  const [sortBy, setSortBy] = useState<SortOption>('name_asc');
  const [selectedParameter, setSelectedParameter] =
    useState<ExtractedParameter | null>(null);

  const extractionQuery = useQuery({
    queryKey: ['project-extraction', projectId, currentUser?.id ?? 'anon'],
    queryFn: ({ signal }) => getProjectExtraction(projectId, signal),
    retry: false,
    enabled:
      EXTRACTION_API_AVAILABLE &&
      Boolean(currentUser) &&
      projectId !== 'default' &&
      backendOnline === true,
  });

  const handleRunExtraction = async () => {
    if (projectId === 'default' || !currentUser) return;
    setIsExtracting(true);
    setExtractError(null);
    try {
      await runProjectExtraction(projectId);
      await extractionQuery.refetch();
    } catch (err) {
      setExtractError(
        err instanceof Error ? err.message : 'Structured extraction failed.',
      );
    } finally {
      setIsExtracting(false);
    }
  };

  const sessionCompletedDocs = useMemo(
    () =>
      managedDocs.filter(
        (d) =>
          d.status === 'completed' &&
          (projectId === 'default' || d.projectId === projectId),
      ),
    [managedDocs, projectId],
  );

  const sessionInProgressDocs = useMemo(
    () =>
      managedDocs.filter((d) =>
        ['queued', 'uploading', 'uploaded', 'processing'].includes(d.status),
      ),
    [managedDocs],
  );

  const isPendingEndpoint =
    !EXTRACTION_API_AVAILABLE ||
    extractionQuery.error instanceof PendingBackendEndpointError;

  const parameters = extractionQuery.data?.parameters ?? [];

  const sourceDocOptions = useMemo(() => {
    const names = new Set<string>();
    for (const p of parameters) {
      if (p.source_document_name) names.add(p.source_document_name);
    }
    if (names.size === 0) {
      for (const d of sessionCompletedDocs) {
        names.add(d.documentName);
      }
    }
    return Array.from(names).sort((a, b) => a.localeCompare(b));
  }, [parameters, sessionCompletedDocs]);

  const domainCounts = useMemo(() => {
    if (!extractionQuery.isSuccess) return null;
    const counts: Record<EngineeringDomain, number> = {
      project_alignment: 0,
      road_geometry: 0,
      pavement_design: 0,
      bridges_structures: 0,
      traffic_transportation: 0,
      hydrology_drainage: 0,
      geotechnical_investigation: 0,
      boq_cost_estimates: 0,
    };
    for (const param of parameters) {
      if (param.domain in counts) {
        counts[param.domain] += 1;
      }
    }
    return counts;
  }, [extractionQuery.isSuccess, parameters]);

  const filteredAndSorted = useMemo(() => {
    const term = search.trim().toLowerCase();
    const filtered = parameters.filter((param) => {
      const matchesDomain =
        selectedDomain === 'all' || param.domain === selectedDomain;
      const matchesDoc =
        sourceDocFilter === 'all' ||
        param.source_document_name === sourceDocFilter;
      const matchesStatus =
        statusFilter === 'all' || param.extraction_status === statusFilter;
      const matchesSearch =
        !term ||
        param.parameter_name.toLowerCase().includes(term) ||
        String(param.extracted_value ?? '')
          .toLowerCase()
          .includes(term) ||
        (param.unit ?? '').toLowerCase().includes(term);

      return matchesDomain && matchesDoc && matchesStatus && matchesSearch;
    });

    return [...filtered].sort((a, b) => {
      if (sortBy === 'name_asc') {
        return a.parameter_name.localeCompare(b.parameter_name);
      }
      if (sortBy === 'name_desc') {
        return b.parameter_name.localeCompare(a.parameter_name);
      }
      const pageA = a.page_number ?? Number.MAX_SAFE_INTEGER;
      const pageB = b.page_number ?? Number.MAX_SAFE_INTEGER;
      return sortBy === 'page_asc' ? pageA - pageB : pageB - pageA;
    });
  }, [
    parameters,
    selectedDomain,
    sourceDocFilter,
    statusFilter,
    search,
    sortBy,
  ]);

  const activeFilters = Boolean(
    search ||
      selectedDomain !== 'all' ||
      sourceDocFilter !== 'all' ||
      statusFilter !== 'all' ||
      sortBy !== 'name_asc',
  );

  const resetFilters = () => {
    setSearch('');
    setSelectedDomain('all');
    setSourceDocFilter('all');
    setStatusFilter('all');
    setSortBy('name_asc');
  };

  const extractionRecord = extractionQuery.data;

  const statusBadge = !EXTRACTION_API_AVAILABLE
    ? { tone: 'pending' as const, label: 'Extraction API Pending' }
    : extractionQuery.isLoading
      ? { tone: 'processing' as const, label: 'Loading' }
      : extractionQuery.isError
        ? { tone: 'failed' as const, label: 'Unavailable' }
        : extractionRecord?.extraction_status === 'completed'
          ? { tone: 'completed' as const, label: 'Completed' }
          : extractionRecord?.extraction_status === 'in_progress'
            ? { tone: 'processing' as const, label: 'In Progress' }
            : extractionRecord?.extraction_status === 'failed'
              ? { tone: 'failed' as const, label: 'Failed' }
              : { tone: 'pending' as const, label: 'Not Started' };

  const currentProjectLabel =
    projectId === 'default'
      ? 'Guest Workspace'
      : `Project ${projectId}`;

  return (
    <div className="space-y-6">
      {/* A. Page Header */}
      <PageHeader
        title="Engineering Data Explorer"
        description="Explore structured engineering information extracted from DPR reports, technical schedules, drawings and supporting documents."
        badgeLabel={statusBadge.label}
        badgeTone={statusBadge.tone}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              loading={extractionQuery.isFetching}
              disabled={projectId === 'default' || !currentUser}
              title="Refresh extracted engineering parameters"
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              onClick={() => void extractionQuery.refetch()}
            >
              Refresh
            </Button>
            <Button
              variant="primary"
              size="sm"
              loading={isExtracting}
              disabled={projectId === 'default' || !currentUser}
              leftIcon={<Play className="h-3.5 w-3.5" />}
              onClick={() => void handleRunExtraction()}
            >
              {isExtracting ? 'Extracting...' : 'Run Extraction'}
            </Button>
          </div>
        }
      />

      {extractError && (
        <ErrorState
          title="Structured extraction error"
          message={extractError}
          onRetry={() => void handleRunExtraction()}
        />
      )}

      {/* Summary Strip (real values only) */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Active DPR Project"
          icon={<Layers className="h-4 w-4" />}
          value={
            projectId === 'default'
              ? 'Guest'
              : projectId
          }
          hint={currentProjectLabel}
        />

        <StatCard
          label="Extracted Parameters"
          icon={<Database className="h-4 w-4" />}
          value={
            extractionRecord && extractionRecord.total_parameters !== null
              ? extractionRecord.total_parameters
              : '—'
          }
          hint={
            EXTRACTION_API_AVAILABLE
              ? 'Returned by extraction service'
              : 'Pending GET /extraction API'
          }
        />

        <StatCard
          label="Documents Processed"
          icon={<FileText className="h-4 w-4" />}
          value={
            extractionRecord && extractionRecord.documents_processed !== null
              ? extractionRecord.documents_processed
              : sessionCompletedDocs.length
          }
          hint={
            extractionRecord && extractionRecord.documents_processed !== null
              ? 'Included in extraction run'
              : 'Raw text extracted in session'
          }
        />

        <StatCard
          label="Extraction Status"
          icon={<Clock3 className="h-4 w-4" />}
          value={statusBadge.label}
          badge={<StatusBadge showDot tone={statusBadge.tone} label={statusBadge.label} />}
        />
      </section>

      {/* B. Engineering Domain Navigation */}
      <EngineeringDomainNav
        selectedDomain={selectedDomain}
        onSelectDomain={(domain) => {
          setSelectedDomain(domain);
          setSelectedParameter(null);
        }}
        domainCounts={domainCounts}
        totalCount={extractionQuery.isSuccess ? parameters.length : null}
      />

      {/* Search & Filters */}
      <FilterBar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search by parameter name, extracted value, or unit..."
        showReset={activeFilters}
        onReset={resetFilters}
      >
        <select
          aria-label="Filter by engineering domain"
          value={selectedDomain}
          onChange={(e) =>
            setSelectedDomain(e.target.value as 'all' | EngineeringDomain)
          }
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
        >
          <option value="all">All Domains</option>
          {Object.values(ENGINEERING_DOMAIN_MAP).map((domain) => (
            <option key={domain.id} value={domain.id}>
              {domain.label}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by source document"
          value={sourceDocFilter}
          onChange={(e) => setSourceDocFilter(e.target.value)}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
        >
          <option value="all">All Source Documents</option>
          {sourceDocOptions.map((docName) => (
            <option key={docName} value={docName}>
              {docName}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by extraction status"
          value={statusFilter}
          onChange={(e) =>
            setStatusFilter(e.target.value as 'all' | ExtractionStatus)
          }
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
        >
          <option value="all">All Statuses</option>
          <option value="extracted">Extracted</option>
          <option value="partial">Partial</option>
          <option value="pending">Pending</option>
          <option value="failed">Failed</option>
          <option value="unverified">Unverified</option>
        </select>

        <div className="flex items-center gap-1.5">
          <ArrowUpDown className="h-3.5 w-3.5 text-slate-400" />
          <select
            aria-label="Sort extracted parameters"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortOption)}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
          >
            <option value="name_asc">Parameter (A–Z)</option>
            <option value="name_desc">Parameter (Z–A)</option>
            <option value="page_asc">Source Page (Asc)</option>
            <option value="page_desc">Source Page (Desc)</option>
          </select>
        </div>
      </FilterBar>

      {/* Main Content Area: Distinct Unavailable / Loading / Error / Empty / Data States */}
      {!EXTRACTION_API_AVAILABLE || isPendingEndpoint ? (
        <div className="space-y-6">
          <ErrorState
            title="Structured Extraction Not Yet Implemented on Backend"
            message={
              sessionInProgressDocs.length > 0
                ? 'Documents are currently processing via single-PDF text extraction, and the backend structured extraction endpoint is not yet implemented.'
                : sessionCompletedDocs.length > 0
                  ? `${sessionCompletedDocs.length} document(s) have raw extracted text available in Document Upload, but structured engineering entity extraction (GET /api/v1/projects/{project_id}/extraction) is not yet implemented on the backend.`
                  : 'Structured engineering entity extraction is not yet implemented on the backend (app/extraction/ is currently a placeholder). Upload DPR PDFs in Document Upload to inspect raw extracted page text.'
            }
            isPendingBackend
            requiredEndpoints={[
              'GET /api/v1/projects/{project_id}/extraction',
              'GET /api/v1/documents/{document_id}/pages',
              'GET /api/v1/documents/{document_id}/file',
            ]}
          />

          {sessionCompletedDocs.length === 0 && (
            <EmptyState
              icon={<FileUp className="h-5 w-5" />}
              title="No DPR Documents Uploaded Yet"
              description="No documents have been uploaded in this session. Upload digital DPR PDFs in Document Upload to inspect extracted page text while structured extraction APIs are developed."
              action={
                <Link to={`/projects/${projectId}/documents`}>
                  <Button
                    variant="primary"
                    size="sm"
                    leftIcon={<FileUp className="h-3.5 w-3.5" />}
                  >
                    Go to Document Upload
                  </Button>
                </Link>
              }
            />
          )}

          <ExtractionSupportedSchemaPanel
            selectedDomain={selectedDomain}
            searchQuery={search}
          />
        </div>
      ) : extractionQuery.isLoading ? (
        <LoadingState label="Loading structured engineering extraction..." />
      ) : extractionQuery.isError ? (
        <ErrorState
          title="Extraction Request Failed"
          message={
            extractionQuery.error instanceof Error
              ? extractionQuery.error.message
              : 'Unable to retrieve structured extraction data from the backend.'
          }
          onRetry={() => void extractionQuery.refetch()}
        />
      ) : extractionRecord?.documents_processed === 0 ? (
        <EmptyState
          icon={<FileUp className="h-5 w-5" />}
          title="No Documents Uploaded"
          description="Upload and process DPR documents for this project before exploring extracted engineering parameters."
          action={
            <Link to={`/projects/${projectId}/documents`}>
              <Button variant="primary" size="sm">
                Upload DPR Documents
              </Button>
            </Link>
          }
        />
      ) : extractionRecord?.extraction_status === 'not_started' ? (
        <EmptyState
          icon={<Clock3 className="h-5 w-5" />}
          title="Documents Uploaded — Extraction Not Yet Started"
          description="Uploaded documents have not been processed through structured engineering extraction yet."
        />
      ) : extractionRecord?.extraction_status === 'in_progress' ? (
        <LoadingState label="Backend structured extraction is currently in progress..." />
      ) : extractionRecord?.extraction_status === 'completed' &&
        parameters.length === 0 ? (
        <EmptyState
          icon={<Database className="h-5 w-5" />}
          title="Processing Completed — No Structured Extraction Available"
          description="Document processing completed, but the backend returned zero structured engineering parameters."
        />
      ) : (
        <div className="space-y-5">
          <ExtractionParameterTable
            parameters={filteredAndSorted}
            selectedParameterId={selectedParameter?.parameter_id ?? null}
            onSelectParameter={setSelectedParameter}
            emptyState={
              <EmptyState
                icon={<Database className="h-5 w-5" />}
                title={
                  selectedDomain === 'all'
                    ? 'No Parameters Match Current Filters'
                    : `No Parameters Found in ${ENGINEERING_DOMAIN_MAP[selectedDomain].label}`
                }
                description="Try selecting another engineering domain or clearing your search and status filters."
                action={
                  activeFilters ? (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={resetFilters}
                    >
                      Clear Filters
                    </Button>
                  ) : undefined
                }
              />
            }
          />

          <ExtractionDetailPanel
            parameter={selectedParameter}
            projectId={projectId}
            sessionDocs={managedDocs}
            onClose={() => setSelectedParameter(null)}
          />
        </div>
      )}
    </div>
  );
}
