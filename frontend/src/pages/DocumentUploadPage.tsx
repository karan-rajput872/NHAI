import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  AlertCircle,
  CheckCircle2,
  Clock3,
  Eye,
  FileText,
  FileUp,
  Info,
  Trash2,
} from 'lucide-react';
import { useParams } from 'react-router-dom';
import { DocumentCategoryBadge } from '../components/documents/DocumentCategoryBadge';
import { DocumentDetailsPanel } from '../components/documents/DocumentDetailsPanel';
import { DocumentStatusBadge } from '../components/documents/DocumentStatusBadge';
import { DocumentUploadModal } from '../components/documents/DocumentUploadModal';
import { PageHeader } from '../components/PageHeader';
import {
  Button,
  DataTable,
  EmptyState,
  ErrorState,
  FilterBar,
  LoadingState,
  SectionHeader,
  StatCard,
  type DataTableColumn,
} from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';
import { PendingBackendEndpointError } from '../services/api';
import {
  formatFileSize,
  getBackendUploadConfig,
  listProjectDocuments,
  CONFIG_API_AVAILABLE,
  PROJECT_DOCUMENTS_API_AVAILABLE,
} from '../services/documentService';
import {
  DOCUMENT_CATEGORIES,
  type DocumentLifecycleStatus,
  type ManagedDocument,
} from '../types/documentManagement';
import type { DprVolumeType } from '../types/dpr';

export function DocumentUploadPage() {
  const { id } = useParams<{ id?: string }>();
  const projectId = id || 'default';

  const {
    backendOnline,
    managedDocs,
    selectedManagedDocId,
    setSelectedManagedDocId,
    isUploading,
    uploadDocumentsBatch,
    removeManagedDoc,
  } = useDprSession();

  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<'all' | DprVolumeType>(
    'all',
  );
  const [statusFilter, setStatusFilter] = useState<
    'all' | DocumentLifecycleStatus
  >('all');

  const configQuery = useQuery({
    queryKey: ['backend-config'],
    queryFn: ({ signal }) => getBackendUploadConfig(signal),
    retry: false,
    enabled: CONFIG_API_AVAILABLE && backendOnline !== false,
  });

  const persistedDocsQuery = useQuery({
    queryKey: ['project-documents', projectId],
    queryFn: ({ signal }) => listProjectDocuments(projectId, signal),
    retry: false,
    enabled:
      PROJECT_DOCUMENTS_API_AVAILABLE &&
      projectId !== 'default' &&
      backendOnline !== false,
  });

  // Merge backend persisted docs (when endpoint exists) with live session docs for this workspace.
  const combinedDocuments: ManagedDocument[] = useMemo(() => {
    const backendDocs: ManagedDocument[] = (persistedDocsQuery.data ?? []).map(
      (doc) => ({
        id: doc.document_id,
        projectId: doc.project_id,
        documentName: doc.document_name,
        category: doc.volume_type,
        fileType: 'PDF',
        fileSizeBytes: doc.file_size_bytes,
        pageCount: doc.page_count,
        totalCharacters: null,
        uploadedAt: doc.processed_at,
        processedAt: doc.processed_at,
        status:
          doc.status === 'completed'
            ? 'completed'
            : doc.status === 'failed'
              ? 'failed'
              : 'processing',
        uploadProgressPct: 100,
        processingStage: null,
        processingMessage: `Backend stage: ${doc.status}`,
        errorMessage: null,
        source: 'project_async_api',
      }),
    );

    const sessionForProject = managedDocs.filter(
      (doc) => projectId === 'default' || doc.projectId === projectId,
    );

    return [...sessionForProject, ...backendDocs];
  }, [managedDocs, persistedDocsQuery.data, projectId]);

  const summaryCounts = useMemo(() => {
    return {
      total: combinedDocuments.length,
      completed: combinedDocuments.filter((d) => d.status === 'completed').length,
      processing: combinedDocuments.filter((d) =>
        ['queued', 'uploading', 'uploaded', 'processing'].includes(d.status),
      ).length,
      failed: combinedDocuments.filter((d) => d.status === 'failed').length,
    };
  }, [combinedDocuments]);

  const categoryCounts = useMemo(() => {
    const counts: Record<DprVolumeType, number> = {
      main_report: 0,
      schedule: 0,
      boq: 0,
      drawing: 0,
      survey_investigation: 0,
      annexure: 0,
    };
    for (const doc of combinedDocuments) {
      counts[doc.category] = (counts[doc.category] ?? 0) + 1;
    }
    return counts;
  }, [combinedDocuments]);

  const filteredDocuments = useMemo(() => {
    const term = search.trim().toLowerCase();
    return combinedDocuments.filter((doc) => {
      const matchesSearch =
        !term || doc.documentName.toLowerCase().includes(term);
      const matchesCategory =
        categoryFilter === 'all' || doc.category === categoryFilter;
      const matchesStatus =
        statusFilter === 'all' || doc.status === statusFilter;
      return matchesSearch && matchesCategory && matchesStatus;
    });
  }, [combinedDocuments, search, categoryFilter, statusFilter]);

  const selectedDocument = useMemo(() => {
    if (combinedDocuments.length === 0) return null;
    if (selectedManagedDocId) {
      const found = combinedDocuments.find(
        (doc) => doc.id === selectedManagedDocId,
      );
      if (found) return found;
    }
    return combinedDocuments[0];
  }, [combinedDocuments, selectedManagedDocId]);

  const columns: DataTableColumn<ManagedDocument>[] = [
    {
      key: 'name',
      header: 'Document Name',
      render: (doc) => (
        <div className="min-w-0">
          <p className="truncate font-medium text-slate-900">
            {doc.documentName}
          </p>
          {doc.errorMessage && (
            <p className="mt-0.5 truncate text-xs text-rose-600">
              {doc.errorMessage}
            </p>
          )}
        </div>
      ),
    },
    {
      key: 'category',
      header: 'Volume / Category',
      render: (doc) => <DocumentCategoryBadge category={doc.category} short />,
    },
    {
      key: 'size',
      header: 'Type & Size',
      render: (doc) => (
        <span className="font-mono text-xs text-slate-700">
          {doc.fileType} &middot; {formatFileSize(doc.fileSizeBytes)}
        </span>
      ),
    },
    {
      key: 'pages',
      header: 'Pages',
      render: (doc) => (
        <span className="text-xs text-slate-700">
          {doc.pageCount !== null ? doc.pageCount : '—'}
        </span>
      ),
    },
    {
      key: 'uploaded',
      header: 'Uploaded',
      render: (doc) => (
        <span className="text-xs text-slate-500">
          {new Date(doc.uploadedAt).toLocaleTimeString([], {
            hour: '2-digit',
            minute: '2-digit',
          })}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Processing Status',
      render: (doc) => (
        <DocumentStatusBadge
          status={doc.status}
          uploadProgressPct={doc.uploadProgressPct}
        />
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (doc) => (
        <div className="inline-flex items-center gap-1.5">
          <Button
            variant={selectedDocument?.id === doc.id ? 'primary' : 'secondary'}
            size="sm"
            leftIcon={<Eye className="h-3.5 w-3.5" />}
            onClick={() => setSelectedManagedDocId(doc.id)}
          >
            Inspect
          </Button>
          {doc.source === 'session_sync_api' && doc.status === 'failed' && (
            <button
              type="button"
              onClick={() => removeManagedDoc(doc.id)}
              aria-label={`Dismiss failed ${doc.documentName}`}
              className="rounded p-1.5 text-slate-400 hover:bg-slate-100 hover:text-rose-600"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      ),
    },
  ];

  const isPendingDocsEndpoint =
    !PROJECT_DOCUMENTS_API_AVAILABLE ||
    persistedDocsQuery.error instanceof PendingBackendEndpointError;

  return (
    <div className="space-y-6">
      {/* A. Header Section */}
      <PageHeader
        title="DPR Documents"
        description={
          projectId === 'default'
            ? 'Temporary browser-session workspace for PDF text extraction. Persistent DPR project storage is not yet supported by the backend.'
            : `All DPR volumes and supporting documents for Project ${projectId} are managed here.`
        }
        badgeLabel={
          projectId === 'default'
            ? 'Temporary Session · Live PDF API'
            : 'Live Single-PDF Extraction'
        }
        badgeTone="live"
        actions={
          <Button
            variant="primary"
            size="md"
            leftIcon={<FileUp className="h-4 w-4" />}
            onClick={() => setUploadModalOpen(true)}
          >
            Upload Documents
          </Button>
        }
      />

      {/* API Scope Banner */}
      <div className="flex items-start gap-2.5 rounded-md border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600 shadow-xs">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-600" />
        <p>
          <strong>Session vs. Project Persistence:</strong> Uploads currently
          run against the live endpoint{' '}
          <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-slate-800">
            POST /api/v1/documents/process
          </code>{' '}
          and are kept in <strong>temporary browser session memory</strong>{' '}
          (cleared on reload). Persistent project volume storage (
          <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-slate-800">
            GET/POST /api/v1/projects/{projectId}/documents
          </code>
          ), background job polling (
          <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-slate-800">
            GET /api/v1/jobs/&#123;job_id&#125;
          </code>
          ), and PDF file streaming are not yet supported by the backend.
        </p>
      </div>

      {/* B. Document Summary */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Total Documents"
          icon={<FileText className="h-4 w-4" />}
          value={summaryCounts.total}
          hint={
            PROJECT_DOCUMENTS_API_AVAILABLE
              ? 'Session + persisted volumes'
              : 'Temporary session intake (in-memory)'
          }
        />
        <StatCard
          label="Successfully Processed"
          icon={<CheckCircle2 className="h-4 w-4 text-emerald-600" />}
          value={summaryCounts.completed}
          hint="Text extraction completed"
        />
        <StatCard
          label="Currently Processing"
          icon={<Clock3 className="h-4 w-4 text-blue-600" />}
          value={summaryCounts.processing}
          hint="Queued, uploading, or processing"
        />
        <StatCard
          label="Failed Documents"
          icon={<AlertCircle className="h-4 w-4 text-rose-600" />}
          value={summaryCounts.failed}
          hint="Upload or extraction failed"
        />
      </section>

      {/* C. Document Categories */}
      <section className="space-y-2.5">
        <SectionHeader
          title="DPR Volume Categories"
          description="Filter documents by standardized NHAI DPR volume classification."
        />
        <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          {DOCUMENT_CATEGORIES.map((cat) => {
            const isSelected = categoryFilter === cat.id;
            return (
              <button
                key={cat.id}
                type="button"
                onClick={() =>
                  setCategoryFilter(isSelected ? 'all' : cat.id)
                }
                className={`flex items-center justify-between rounded-lg border px-4 py-3 text-left transition-colors ${
                  isSelected
                    ? 'border-blue-500 bg-blue-50/70'
                    : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50'
                }`}
              >
                <DocumentCategoryBadge category={cat.id} />
                <span className="font-mono text-xs font-semibold text-slate-700">
                  {categoryCounts[cat.id]}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* D. Document List */}
      <section className="space-y-3">
        <SectionHeader
          title="Document Intake & Registry"
          description="Search, filter, and inspect DPR documents processed in this session."
        />

        <FilterBar
          searchValue={search}
          onSearchChange={setSearch}
          searchPlaceholder="Search by document filename..."
          showReset={Boolean(
            search || categoryFilter !== 'all' || statusFilter !== 'all',
          )}
          onReset={() => {
            setSearch('');
            setCategoryFilter('all');
            setStatusFilter('all');
          }}
        >
          <select
            aria-label="Filter by document category"
            value={categoryFilter}
            onChange={(e) =>
              setCategoryFilter(e.target.value as 'all' | DprVolumeType)
            }
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
          >
            <option value="all">All Categories</option>
            {DOCUMENT_CATEGORIES.map((cat) => (
              <option key={cat.id} value={cat.id}>
                {cat.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by processing status"
            value={statusFilter}
            onChange={(e) =>
              setStatusFilter(
                e.target.value as 'all' | DocumentLifecycleStatus,
              )
            }
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
          >
            <option value="all">All Statuses</option>
            <option value="uploaded">Uploaded</option>
            <option value="queued">Queued</option>
            <option value="uploading">Uploading</option>
            <option value="processing">Processing</option>
            <option value="completed">Completed</option>
            <option value="failed">Failed</option>
          </select>
        </FilterBar>

        {PROJECT_DOCUMENTS_API_AVAILABLE && persistedDocsQuery.isLoading ? (
          <LoadingState label="Loading project document registry..." />
        ) : (
          <DataTable
            columns={columns}
            data={filteredDocuments}
            keyExtractor={(doc) => doc.id}
            emptyState={
              combinedDocuments.length > 0 ? (
                <EmptyState
                  icon={<FileText className="h-5 w-5" />}
                  title="No Matching Documents"
                  description="No uploaded documents match your search query or selected category/status filters."
                  action={
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => {
                        setSearch('');
                        setCategoryFilter('all');
                        setStatusFilter('all');
                      }}
                    >
                      Clear Filters
                    </Button>
                  }
                />
              ) : (
                <EmptyState
                  icon={<FileUp className="h-5 w-5" />}
                  title="No DPR Documents Uploaded Yet"
                  description="Select one or more PDF files, assign DPR volume categories, and upload them to inspect extracted text and page references."
                  action={
                    <Button
                      variant="primary"
                      size="sm"
                      leftIcon={<FileUp className="h-3.5 w-3.5" />}
                      onClick={() => setUploadModalOpen(true)}
                    >
                      Upload Documents
                    </Button>
                  }
                />
              )
            }
          />
        )}
      </section>

      {/* Document Details & Paginated Preview */}
      {selectedDocument && (
        <DocumentDetailsPanel
          document={selectedDocument}
          onClose={() => setSelectedManagedDocId(null)}
        />
      )}

      {/* Pending Backend Contract Status for Project Persistence */}
      {projectId !== 'default' && !PROJECT_DOCUMENTS_API_AVAILABLE && (
        <ErrorState
          title="Persisted Project Volume Storage — Pending Backend API"
          message="Documents uploaded above are processed live via POST /api/v1/documents/process in browser session memory. Persisted multi-volume project storage and async job polling await backend implementation."
          isPendingBackend={isPendingDocsEndpoint}
          requiredEndpoints={[
            'GET /api/v1/config',
            'POST /api/v1/projects/{project_id}/documents',
            'GET /api/v1/projects/{project_id}/documents',
            'GET /api/v1/jobs/{job_id}',
            'GET /api/v1/documents/{document_id}/file',
            'GET /api/v1/documents/{document_id}/pages',
          ]}
        />
      )}

      <DocumentUploadModal
        open={uploadModalOpen}
        projectId={projectId}
        isUploading={isUploading}
        maxUploadSizeMb={configQuery.data?.max_upload_size_mb}
        onClose={() => setUploadModalOpen(false)}
        onStartUpload={uploadDocumentsBatch}
      />
    </div>
  );
}
