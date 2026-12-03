import { useEffect, useState } from 'react';
import { FileSearch, FileText } from 'lucide-react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { PageHeader } from '../components/PageHeader';
import { EmptyState, ErrorState } from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';

export function EvidenceInspectorPage() {
  const { id, findingId } = useParams<{ id?: string; findingId?: string }>();
  const [searchParams] = useSearchParams();
  const requestedDoc = searchParams.get('doc');
  const requestedPageParam = searchParams.get('page');
  const requestedPage = requestedPageParam ? Number(requestedPageParam) : null;

  const projectId = id || 'default';
  const {
    backendOnline,
    processedDocs,
    selectedDocIndex,
    setSelectedDocIndex,
  } = useDprSession();

  const [highlightedPage, setHighlightedPage] = useState<number | null>(
    requestedPage && Number.isFinite(requestedPage) ? requestedPage : null,
  );

  useEffect(() => {
    if (requestedDoc && processedDocs.length > 0) {
      const idx = processedDocs.findIndex(
        (d) => d.document_name.toLowerCase() === requestedDoc.toLowerCase(),
      );
      if (idx >= 0) {
        setSelectedDocIndex(idx);
      }
    }
    if (requestedPage && Number.isFinite(requestedPage)) {
      setHighlightedPage(requestedPage);
    }
  }, [requestedDoc, requestedPage, processedDocs, setSelectedDocIndex]);

  const activeDoc = processedDocs[selectedDocIndex] ?? processedDocs[0] ?? null;

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Evidence Inspector${findingId && findingId !== 'latest' ? ` — ${findingId}` : ''}`}
        description="Inspect source-document page references, extracted text blocks, and future PDF bounding-box citations."
        badgeLabel={activeDoc ? 'Session Text Preview' : 'Pending Backend API'}
        badgeTone={activeDoc ? 'live' : 'pending'}
      />

      {activeDoc ? (
        <section className="grid gap-4 lg:grid-cols-12">
          <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs lg:col-span-4">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <h2 className="text-sm font-semibold text-slate-900">
                Session Document Pages
              </h2>
              {processedDocs.length > 1 && (
                <select
                  aria-label="Select processed document"
                  value={selectedDocIndex}
                  onChange={(e) => {
                    setSelectedDocIndex(Number(e.target.value));
                    setHighlightedPage(null);
                  }}
                  className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-800"
                >
                  {processedDocs.map((doc, idx) => (
                    <option
                      key={`${doc.document_name}-${doc.processed_at}`}
                      value={idx}
                    >
                      {doc.document_name}
                    </option>
                  ))}
                </select>
              )}
            </div>
            <p className="mt-2 truncate text-xs text-slate-500">
              {activeDoc.document_name} ({activeDoc.page_count} pages)
            </p>
            <ul className="mt-3 max-h-[380px] space-y-1.5 overflow-y-auto text-xs">
              {activeDoc.pages.map((page) => {
                const isSelected = highlightedPage === page.page_number;
                return (
                  <li key={page.page_number}>
                    <button
                      type="button"
                      onClick={() => setHighlightedPage(page.page_number)}
                      className={`flex w-full items-center justify-between rounded border px-3 py-2 text-left transition-colors ${
                        isSelected
                          ? 'border-blue-500 bg-blue-50 text-blue-900'
                          : 'border-slate-200 bg-slate-50 text-slate-800 hover:bg-slate-100'
                      }`}
                    >
                      <span className="flex items-center gap-2 font-medium">
                        <FileText className="h-3.5 w-3.5 text-slate-500" />
                        Page {page.page_number}
                      </span>
                      <span className="text-slate-500">
                        {page.char_count.toLocaleString()} chars
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs lg:col-span-8">
            <div className="border-b border-slate-200 pb-3">
              <h2 className="text-sm font-semibold text-slate-900">
                Extracted Page Reference Stream
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Embedded PDF canvas highlighting requires durable document IDs
                and{' '}
                <code className="font-mono">
                  GET /api/v1/documents/&#123;document_id&#125;/file
                </code>
                .
              </p>
            </div>
            <div className="mt-3 max-h-[420px] space-y-3 overflow-y-auto pr-1">
              {(highlightedPage !== null
                ? activeDoc.pages.filter(
                    (p) => p.page_number === highlightedPage,
                  )
                : activeDoc.pages.slice(0, 10)
              ).map((page) => (
                <div
                  key={page.page_number}
                  className="rounded border border-slate-200 bg-slate-50"
                >
                  <div className="flex items-center justify-between border-b border-slate-200 bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-700">
                    <span>
                      Page {page.page_number} of {activeDoc.page_count}
                    </span>
                    {highlightedPage !== null && (
                      <button
                        type="button"
                        onClick={() => setHighlightedPage(null)}
                        className="text-blue-600 hover:underline"
                      >
                        Show pages 1&ndash;10
                      </button>
                    )}
                  </div>
                  <pre className="whitespace-pre-wrap break-words p-3 font-mono text-xs text-slate-800">
                    {page.text || '[No extractable text found on this page]'}
                  </pre>
                </div>
              ))}
            </div>
          </div>
        </section>
      ) : (
        <div className="space-y-4">
          <EmptyState
            icon={<FileSearch className="h-5 w-5" />}
            title="No Source Document Loaded"
            description="Upload a DPR PDF in Document Upload to inspect extracted page-level references, or await backend PDF streaming and citation endpoints."
            action={
              <Link
                to={`/projects/${projectId}/documents`}
                className="text-xs font-medium text-blue-600 hover:underline"
              >
                Go to Document Upload &rarr;
              </Link>
            }
          />

          <ErrorState
            title="Evidence Citation & PDF Streaming — Pending Backend API"
            message="Side-by-side PDF rendering with bounding-box highlights requires persistent document storage and evidence citation APIs."
            isPendingBackend={backendOnline !== false}
            requiredEndpoints={[
              'GET /api/v1/documents/{document_id}/file',
              'GET /api/v1/projects/{project_id}/findings',
            ]}
          />
        </div>
      )}
    </div>
  );
}
