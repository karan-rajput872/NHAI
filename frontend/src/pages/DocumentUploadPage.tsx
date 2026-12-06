import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  AlertCircle,
  CheckCircle2,
  Clock3,
  Download,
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
  FilterBar,
  LoadingState,
  StatCard,
  type DataTableColumn,
} from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';
import {
  downloadDocumentBlob,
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
    currentUser,
    isAuthenticated,
    isAuthLoading,
    authError,
    startGuestSession,
    managedDocs,
    selectedManagedDocId,
    setSelectedManagedDocId,
    isUploading,
    uploadDocumentsBatch,
    removeManagedDoc,
  } = useDprSession();

  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [showPersistenceInfo, setShowPersistenceInfo] = useState(false);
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
    enabled: CONFIG_API_AVAILABLE && backendOnline === true,
  });

  const persistedDocsQuery = useQuery({
    queryKey: ['project-documents', projectId, currentUser?.id ?? 'anon'],
    queryFn: ({ signal }) => listProjectDocuments(projectId, signal),
    retry: false,
    enabled:
      PROJECT_DOCUMENTS_API_AVAILABLE &&
      Boolean(currentUser) &&
      projectId !== 'default' &&
      backendOnline === true,
  });

  // Merge backend persisted docs (when signed in to a project) with live session docs.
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
        processingMessage: `Backend status: ${doc.status}`,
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
      header: 'Filename',
      render: (doc) => (
        <div className="min-w-0 max-w-xs sm:max-w-sm">
          <p className="truncate font-medium text-slate-900">
            {doc.documentName}
          </p>
          <p className="text-[11px] text-slate-500">
            {doc.fileType} &middot; {formatFileSize(doc.fileSizeBytes)}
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
      header: 'Category',
      render: (doc) => <DocumentCategoryBadge category={doc.category} short />,
    },
    {
      key: 'pages',
      header: 'Pages',
      render: (doc) => (
        <span className="font-mono text-xs text-slate-700">
          {doc.pageCount !== null ? doc.pageCount : '—'}
        </span>
      ),
    },
    {
      key: 'uploaded',
      header: 'Upload Date',
      render: (doc) => (
        <span className="whitespace-nowrap text-xs text-slate-600">
          {new Date(doc.uploadedAt).toLocaleDateString(undefined, {
            month: 'short',
            day: 'numeric',
          })}{' '}
          &middot;{' '}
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
          {doc.status === 'completed' && doc.source === 'project_async_api' && (
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<Download className="h-3.5 w-3.5" />}
              onClick={() => {
                void downloadDocumentBlob(doc.id).then((blob) => {
                  const url = URL.createObjectURL(blob);
                  const a = document.createElement('a');
                  a.href = url;
                  a.download = doc.documentName || 'document.pdf';
                  a.click();
                  URL.revokeObjectURL(url);
                });
              }}
            >
              Download
            </Button>
          )}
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

  const isTempSession = projectId === 'default' || !currentUser;

  return (
    <div className="space-y-4">
      {/* A. Compact Page Header */}
      <PageHeader
        title="DPR Documents"
        description={`Workspace: ${
          projectId === 'default' ? 'Temporary session' : `Project ${projectId}`
        }`}
        badgeLabel={isTempSession ? 'Temporary session' : 'Persisted project'}
        badgeTone={isTempSession ? 'warning' : 'live'}
        actions={
          <>
            <button
              type="button"
              onClick={() => setShowPersistenceInfo((prev) => !prev)}
              aria-expanded={showPersistenceInfo}
              title="About session vs. project storage"
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              <Info className="h-3.5 w-3.5 text-slate-500" />
              <span className="hidden sm:inline">Storage info</span>
            </button>
            <Button
              variant="primary"
              size="sm"
              leftIcon={<FileUp className="h-3.5 w-3.5" />}
              onClick={() => setUploadModalOpen(true)}
            >
              Upload Documents
            </Button>
          </>
        }
      />

      {!isAuthenticated && !isAuthLoading && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-950"
        >
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
            <div>
              <p className="font-semibold">Guest workspace session unavailable</p>
              <p className="mt-0.5 text-amber-900">
                {authError ||
                  'Initialize an isolated guest workspace to upload and persist DPR PDFs.'}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void startGuestSession()}
            >
              Retry Guest Workspace
            </Button>
          </div>
        </div>
      )}

      {showPersistenceInfo && (
        <div className="rounded-md border border-slate-200 bg-white px-3.5 py-2.5 text-xs text-slate-600">
          {isTempSession
            ? 'Files uploaded in Guest workspace are processed via POST /api/v1/documents/process. Create or select a DPR project for persisted database storage.'
            : `Documents uploaded inside Project ${projectId} are stored against your guest backend project workspace.`}
        </div>
      )}

      {/* B. Compact Statistics Row */}
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard
          label="Total Documents"
          icon={<FileText className="h-3.5 w-3.5 text-slate-500" />}
          value={summaryCounts.total}
        />
        <StatCard
          label="Processed"
          icon={<CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />}
          value={summaryCounts.completed}
        />
        <StatCard
          label="Processing"
          icon={<Clock3 className="h-3.5 w-3.5 text-blue-600" />}
          value={summaryCounts.processing}
        />
        <StatCard
          label="Failed"
          icon={<AlertCircle className="h-3.5 w-3.5 text-rose-600" />}
          value={summaryCounts.failed}
        />
      </section>

      {/* C. Compact Category Filter Chips */}
      <section aria-label="Document categories" className="flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          onClick={() => setCategoryFilter('all')}
          className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
            categoryFilter === 'all'
              ? 'border-blue-600 bg-blue-600 text-white'
              : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
          }`}
        >
          <span>All</span>
          <span
            className={`font-mono text-[11px] ${
              categoryFilter === 'all' ? 'text-blue-100' : 'text-slate-500'
            }`}
          >
            {summaryCounts.total}
          </span>
        </button>
        {DOCUMENT_CATEGORIES.map((cat) => {
          const isSelected = categoryFilter === cat.id;
          return (
            <button
              key={cat.id}
              type="button"
              onClick={() => setCategoryFilter(isSelected ? 'all' : cat.id)}
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                isSelected
                  ? 'border-blue-600 bg-blue-50 text-blue-800'
                  : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
              }`}
            >
              <span>{cat.label}</span>
              <span className="font-mono text-[11px] text-slate-500">
                {categoryCounts[cat.id]}
              </span>
            </button>
          );
        })}
      </section>

      {/* D & E. Search, Filters & Document Registry */}
      <section className="space-y-3">
        <FilterBar
          searchValue={search}
          onSearchChange={setSearch}
          searchPlaceholder="Search by filename..."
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
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700"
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
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700"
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
                  title="No matching documents"
                  description="Adjust your filename search or category/status filters."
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
                  title="No DPR documents uploaded"
                  description="Upload one or more PDF volumes to extract page text and inspect contents."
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
