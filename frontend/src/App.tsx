import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  RefreshCw,
  Server,
} from 'lucide-react';
import { DocumentDetailView } from './components/DocumentDetailView';
import { DocumentLibrary } from './components/DocumentLibrary';
import { Sidebar } from './components/Sidebar';
import { UploadSection } from './components/UploadSection';
import { ValidationPlaceholder } from './components/ValidationPlaceholder';
import {
  deleteDocumentById,
  fetchDocuments,
  fetchHealth,
  uploadDocument,
} from './services/api';
import type {
  DocumentListItem,
  DocumentStatus,
  DocumentType,
  DocumentUploadResponse,
  HealthStatus,
  NavSection,
} from './types/document';

export function App() {
  const [activeSection, setActiveSection] = useState<NavSection>('overview');
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [lastUploadResult, setLastUploadResult] =
    useState<DocumentUploadResponse | null>(null);

  const [documents, setDocuments] = useState<DocumentListItem[]>([]);
  const [totalRecords, setTotalRecords] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(10);
  const [totalPages, setTotalPages] = useState(0);
  const [isLoadingDocs, setIsLoadingDocs] = useState(false);
  const [docsError, setDocsError] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState<DocumentType | ''>('');
  const [statusFilter, setStatusFilter] = useState<DocumentStatus | ''>('');

  const [selectedDocId, setSelectedDocId] = useState<string | null>(null);
  const [bannerMessage, setBannerMessage] = useState<string | null>(null);

  const checkBackendHealth = useCallback(async () => {
    setHealthError(null);
    try {
      const result = await fetchHealth();
      setHealth(result);
      setBackendOnline(true);
    } catch (err) {
      setHealth(null);
      setBackendOnline(false);
      setHealthError(
        err instanceof Error ? err.message : 'Unable to reach backend API.',
      );
    }
  }, []);

  const loadDocuments = useCallback(async () => {
    setIsLoadingDocs(true);
    setDocsError(null);
    try {
      const res = await fetchDocuments({
        page,
        pageSize,
        search,
        documentType: typeFilter,
        status: statusFilter,
      });
      setDocuments(res.items);
      setTotalRecords(res.total_records);
      setTotalPages(res.total_pages);
    } catch (err) {
      setDocsError(
        err instanceof Error ? err.message : 'Failed to load documents.',
      );
    } finally {
      setIsLoadingDocs(false);
    }
  }, [page, pageSize, search, typeFilter, statusFilter]);

  useEffect(() => {
    void checkBackendHealth();
  }, [checkBackendHealth]);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  const handleUpload = async (file: File, documentType: DocumentType) => {
    setIsUploading(true);
    setUploadError(null);
    setBannerMessage(null);
    try {
      const result = await uploadDocument(file, documentType);
      setLastUploadResult(result);
      setSelectedDocId(result.id);
      setPage(1);
      await loadDocuments();
    } catch (err) {
      setUploadError(
        err instanceof Error
          ? err.message
          : 'An unexpected error occurred while processing the PDF.',
      );
    } finally {
      setIsUploading(false);
    }
  };

  const handleOpenDocument = (documentId: string) => {
    setSelectedDocId(documentId);
    setActiveSection('detail');
  };

  const handleDeleteDocument = async (documentId: string) => {
    setBannerMessage(null);
    setDocsError(null);
    try {
      const res = await deleteDocumentById(documentId);
      if (selectedDocId === documentId) {
        setSelectedDocId(null);
        if (activeSection === 'detail') {
          setActiveSection('library');
        }
      }
      setBannerMessage(res.message);
      await loadDocuments();
    } catch (err) {
      setDocsError(
        err instanceof Error ? err.message : 'Failed to delete document.',
      );
    }
  };

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <Sidebar
        activeSection={activeSection}
        onSelect={setActiveSection}
        backendOnline={backendOnline}
        hasSelectedDocument={selectedDocId !== null}
      />

      <div className="flex flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              Highway DPR Validation Workspace
            </h2>
            <p className="text-xs text-slate-500">
              NHAI Innovation Hackathon 8.0 — Stage 2 Document Management &
              Extraction
            </p>
          </div>

          <button
            type="button"
            onClick={() => void checkBackendHealth()}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Check API Health
          </button>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 space-y-6 p-6">
          {backendOnline === false && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <div>
                <p className="font-medium">Backend API is unreachable</p>
                <p className="mt-0.5 text-xs text-amber-800">
                  {healthError || 'Ensure the FastAPI server is running.'}
                </p>
              </div>
            </div>
          )}

          {bannerMessage && (
            <div className="flex items-center justify-between rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                <span>{bannerMessage}</span>
              </div>
              <button
                type="button"
                onClick={() => setBannerMessage(null)}
                className="text-xs font-medium text-emerald-700 hover:underline"
              >
                Dismiss
              </button>
            </div>
          )}

          {activeSection === 'overview' && (
            <>
              <section className="grid gap-4 sm:grid-cols-3">
                <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs">
                  <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
                    <Server className="h-4 w-4" />
                    <span>Backend Status</span>
                  </div>
                  <p className="mt-2 text-lg font-semibold text-slate-900">
                    {backendOnline === true
                      ? `Online (${health?.version ?? 'v0.2.0'})`
                      : backendOnline === false
                        ? 'Offline'
                        : 'Checking...'}
                  </p>
                </div>

                <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs">
                  <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
                    <FileText className="h-4 w-4" />
                    <span>Persisted Documents</span>
                  </div>
                  <p className="mt-2 text-lg font-semibold text-slate-900">
                    {totalRecords}
                  </p>
                </div>

                <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs">
                  <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
                    <FileText className="h-4 w-4" />
                    <span>Pages on Current View</span>
                  </div>
                  <p className="mt-2 text-lg font-semibold text-slate-900">
                    {documents.reduce((acc, d) => acc + d.page_count, 0)}
                  </p>
                </div>
              </section>

              <UploadSection
                isUploading={isUploading}
                errorMessage={uploadError}
                lastResult={lastUploadResult}
                onUpload={handleUpload}
                onOpenDocument={handleOpenDocument}
              />

              <DocumentLibrary
                documents={documents}
                totalRecords={totalRecords}
                page={page}
                pageSize={pageSize}
                totalPages={totalPages}
                isLoading={isLoadingDocs}
                errorMessage={docsError}
                search={search}
                documentTypeFilter={typeFilter}
                statusFilter={statusFilter}
                onSearchChange={(val) => {
                  setSearch(val);
                  setPage(1);
                }}
                onTypeFilterChange={(val) => {
                  setTypeFilter(val);
                  setPage(1);
                }}
                onStatusFilterChange={(val) => {
                  setStatusFilter(val);
                  setPage(1);
                }}
                onPageChange={setPage}
                onRefresh={() => void loadDocuments()}
                onSelectDocument={handleOpenDocument}
                onDeleteDocument={handleDeleteDocument}
              />

              <ValidationPlaceholder />
            </>
          )}

          {activeSection === 'upload' && (
            <UploadSection
              isUploading={isUploading}
              errorMessage={uploadError}
              lastResult={lastUploadResult}
              onUpload={handleUpload}
              onOpenDocument={handleOpenDocument}
            />
          )}

          {activeSection === 'library' && (
            <DocumentLibrary
              documents={documents}
              totalRecords={totalRecords}
              page={page}
              pageSize={pageSize}
              totalPages={totalPages}
              isLoading={isLoadingDocs}
              errorMessage={docsError}
              search={search}
              documentTypeFilter={typeFilter}
              statusFilter={statusFilter}
              onSearchChange={(val) => {
                setSearch(val);
                setPage(1);
              }}
              onTypeFilterChange={(val) => {
                setTypeFilter(val);
                setPage(1);
              }}
              onStatusFilterChange={(val) => {
                setStatusFilter(val);
                setPage(1);
              }}
              onPageChange={setPage}
              onRefresh={() => void loadDocuments()}
              onSelectDocument={handleOpenDocument}
              onDeleteDocument={handleDeleteDocument}
            />
          )}

          {activeSection === 'detail' && selectedDocId && (
            <DocumentDetailView
              documentId={selectedDocId}
              onBack={() => setActiveSection('library')}
              onDelete={handleDeleteDocument}
            />
          )}

          {activeSection === 'validation' && <ValidationPlaceholder />}
        </main>
      </div>
    </div>
  );
}

export default App;
