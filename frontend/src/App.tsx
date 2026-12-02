import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  FileText,
  RefreshCw,
  Server,
} from 'lucide-react';
import { ProcessingStatus } from './components/ProcessingStatus';
import { Sidebar } from './components/Sidebar';
import { UploadSection } from './components/UploadSection';
import { ValidationPlaceholder } from './components/ValidationPlaceholder';
import { fetchHealth, processDocument } from './services/api';
import type {
  DocumentProcessResponse,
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
  const [processedDocs, setProcessedDocs] = useState<DocumentProcessResponse[]>(
    [],
  );
  const [selectedDocIndex, setSelectedDocIndex] = useState(0);

  const checkBackendHealth = async () => {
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
  };

  useEffect(() => {
    void checkBackendHealth();
  }, []);

  const handleUpload = async (file: File) => {
    setIsUploading(true);
    setUploadError(null);
    try {
      const result = await processDocument(file);
      setProcessedDocs((prev) => [result, ...prev]);
      setSelectedDocIndex(0);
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

  const totalPagesProcessed = processedDocs.reduce(
    (sum, doc) => sum + doc.page_count,
    0,
  );

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <Sidebar
        activeSection={activeSection}
        onSelect={setActiveSection}
        backendOnline={backendOnline}
      />

      <div className="flex flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              Highway DPR Validation Workspace
            </h2>
            <p className="text-xs text-slate-500">
              NHAI Innovation Hackathon 8.0 — Foundation Prototype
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

        <main className="mx-auto w-full max-w-5xl flex-1 space-y-6 p-6">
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
                      ? `Online (${health?.version ?? 'v0.1.0'})`
                      : backendOnline === false
                        ? 'Offline'
                        : 'Checking...'}
                  </p>
                </div>

                <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs">
                  <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
                    <FileText className="h-4 w-4" />
                    <span>Documents Processed (Session)</span>
                  </div>
                  <p className="mt-2 text-lg font-semibold text-slate-900">
                    {processedDocs.length}
                  </p>
                </div>

                <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs">
                  <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
                    <FileText className="h-4 w-4" />
                    <span>Total Pages Extracted</span>
                  </div>
                  <p className="mt-2 text-lg font-semibold text-slate-900">
                    {totalPagesProcessed}
                  </p>
                </div>
              </section>

              <UploadSection
                isUploading={isUploading}
                errorMessage={uploadError}
                lastResult={processedDocs[0] ?? null}
                onUpload={handleUpload}
              />

              <ProcessingStatus
                documents={processedDocs}
                selectedDocIndex={selectedDocIndex}
                onSelectDoc={setSelectedDocIndex}
              />

              <ValidationPlaceholder />
            </>
          )}

          {activeSection === 'upload' && (
            <UploadSection
              isUploading={isUploading}
              errorMessage={uploadError}
              lastResult={processedDocs[0] ?? null}
              onUpload={handleUpload}
            />
          )}

          {activeSection === 'status' && (
            <ProcessingStatus
              documents={processedDocs}
              selectedDocIndex={selectedDocIndex}
              onSelectDoc={setSelectedDocIndex}
            />
          )}

          {activeSection === 'validation' && <ValidationPlaceholder />}
        </main>
      </div>
    </div>
  );
}

export default App;
