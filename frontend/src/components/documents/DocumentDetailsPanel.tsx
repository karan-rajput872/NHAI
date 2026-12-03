import { useEffect, useMemo, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  FileSearch,
  Info,
  Search,
  X,
} from 'lucide-react';
import {
  DOCUMENT_STREAM_API_AVAILABLE,
  formatFileSize,
} from '../../services/documentService';
import type { ManagedDocument } from '../../types/documentManagement';
import { Button } from '../ui/Button';
import { EmptyState } from '../ui/EmptyState';
import { DocumentCategoryBadge } from './DocumentCategoryBadge';
import { DocumentStatusBadge } from './DocumentStatusBadge';
import { ProcessingStatusPanel } from './ProcessingStatusPanel';

const PAGES_PER_VIEW = 10;

interface DocumentDetailsPanelProps {
  document: ManagedDocument | null;
  onClose?: () => void;
}

export function DocumentDetailsPanel({
  document,
  onClose,
}: DocumentDetailsPanelProps) {
  const [pageSliceIndex, setPageSliceIndex] = useState(0);
  const [searchQuery, setSearchQuery] = useState('');

  useEffect(() => {
    setPageSliceIndex(0);
    setSearchQuery('');
  }, [document?.id]);

  const filteredPages = useMemo(() => {
    const pages = document?.pages ?? [];
    const term = searchQuery.trim().toLowerCase();
    if (!term) return pages;
    return pages.filter((page) => page.text.toLowerCase().includes(term));
  }, [document?.pages, searchQuery]);

  const totalSlices = Math.max(
    1,
    Math.ceil(filteredPages.length / PAGES_PER_VIEW),
  );
  const safeSliceIndex = Math.min(pageSliceIndex, totalSlices - 1);
  const visiblePages = filteredPages.slice(
    safeSliceIndex * PAGES_PER_VIEW,
    (safeSliceIndex + 1) * PAGES_PER_VIEW,
  );

  if (!document) {
    return (
      <EmptyState
        icon={<FileSearch className="h-5 w-5" />}
        title="No Document Selected"
        description="Select a document from the DPR document list to inspect metadata, processing stages, and extracted page text."
      />
    );
  }

  return (
    <section className="space-y-5 rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 pb-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="truncate text-base font-semibold text-slate-900">
              {document.documentName}
            </h2>
            <DocumentCategoryBadge category={document.category} />
            <DocumentStatusBadge
              status={document.status}
              uploadProgressPct={document.uploadProgressPct}
            />
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Document ID: <span className="font-mono">{document.id}</span>
          </p>
        </div>

        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close document details"
            className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Metadata Grid */}
      <dl className="grid gap-4 rounded-md border border-slate-200 bg-slate-50 p-4 text-xs sm:grid-cols-2 lg:grid-cols-6">
        <div>
          <dt className="text-slate-500">Storage Scope</dt>
          <dd className="mt-1 font-semibold text-slate-900">
            {document.source === 'session_sync_api'
              ? 'Temporary Session'
              : 'Persisted Project'}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">File Type &amp; Size</dt>
          <dd className="mt-1 font-semibold text-slate-900">
            {document.fileType} &middot; {formatFileSize(document.fileSizeBytes)}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Page Count</dt>
          <dd className="mt-1 font-semibold text-slate-900">
            {document.pageCount !== null ? document.pageCount : '—'}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Extracted Characters</dt>
          <dd className="mt-1 font-semibold text-slate-900">
            {document.totalCharacters !== null
              ? document.totalCharacters.toLocaleString()
              : '—'}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Uploaded At</dt>
          <dd className="mt-1 font-semibold text-slate-900">
            {new Date(document.uploadedAt).toLocaleString()}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Processed At</dt>
          <dd className="mt-1 font-semibold text-slate-900">
            {document.processedAt
              ? new Date(document.processedAt).toLocaleString()
              : '—'}
          </dd>
        </div>
      </dl>

      {document.errorMessage && (
        <div
          role="alert"
          className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800"
        >
          <strong>Processing Error:</strong> {document.errorMessage}
        </div>
      )}

      {/* Processing Status Pipeline */}
      <ProcessingStatusPanel document={document} />

      {/* PDF Binary Streaming Notice */}
      {!DOCUMENT_STREAM_API_AVAILABLE && (
        <div className="flex items-start gap-2.5 rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-600" />
          <p>
            <strong>PDF Canvas Preview Unavailable:</strong> Original PDF binary
            preview requires{' '}
            <code className="rounded bg-white px-1 py-0.5 font-mono text-slate-800">
              GET /api/v1/documents/&#123;document_id&#125;/file
            </code>{' '}
            on the backend. Below is the live extracted page-by-page text
            returned by the backend.
          </p>
        </div>
      )}

      {/* Paginated Extracted Text Viewer */}
      {document.pages && document.pages.length > 0 && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Extracted Page Text ({filteredPages.length} of{' '}
                {document.pages.length} pages)
              </h3>
              <p className="text-xs text-slate-500">
                Paginated at {PAGES_PER_VIEW} pages per view to keep large DPR
                DOM rendering responsive.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                <input
                  type="search"
                  value={searchQuery}
                  onChange={(e) => {
                    setSearchQuery(e.target.value);
                    setPageSliceIndex(0);
                  }}
                  placeholder="Search text in pages..."
                  aria-label="Search extracted text"
                  className="rounded-md border border-slate-300 bg-white py-1.5 pl-8 pr-3 text-xs text-slate-900"
                />
              </div>

              <div className="flex items-center gap-1.5">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={safeSliceIndex === 0}
                  onClick={() =>
                    setPageSliceIndex((prev) => Math.max(0, prev - 1))
                  }
                  leftIcon={<ChevronLeft className="h-3.5 w-3.5" />}
                >
                  Prev
                </Button>
                <span className="px-1.5 font-mono text-xs text-slate-600">
                  {safeSliceIndex + 1} / {totalSlices}
                </span>
                {totalSlices > 2 && (
                  <select
                    aria-label="Jump to page range"
                    value={safeSliceIndex}
                    onChange={(e) => setPageSliceIndex(Number(e.target.value))}
                    className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700"
                  >
                    {Array.from({ length: totalSlices }).map((_, idx) => {
                      const start = idx * PAGES_PER_VIEW + 1;
                      const end = Math.min(
                        filteredPages.length,
                        (idx + 1) * PAGES_PER_VIEW,
                      );
                      return (
                        <option key={idx} value={idx}>
                          Range {start}–{end}
                        </option>
                      );
                    })}
                  </select>
                )}
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={safeSliceIndex >= totalSlices - 1}
                  onClick={() =>
                    setPageSliceIndex((prev) =>
                      Math.min(totalSlices - 1, prev + 1),
                    )
                  }
                  leftIcon={<ChevronRight className="h-3.5 w-3.5" />}
                >
                  Next
                </Button>
              </div>
            </div>
          </div>

          {visiblePages.length === 0 ? (
            <EmptyState
              title="No matching pages"
              description="No extracted pages contain your search term."
            />
          ) : (
            <div className="max-h-[480px] space-y-3 overflow-y-auto pr-1">
              {visiblePages.map((page) => (
                <div
                  key={page.page_number}
                  className="rounded-md border border-slate-200 bg-slate-50"
                >
                  <div className="flex items-center justify-between border-b border-slate-200 bg-slate-100 px-3.5 py-2 text-xs font-medium text-slate-700">
                    <span>
                      {document.documentName} &mdash; Page {page.page_number} of{' '}
                      {document.pageCount}
                    </span>
                    <span>{page.char_count.toLocaleString()} chars</span>
                  </div>
                  <pre className="whitespace-pre-wrap break-words p-3.5 font-mono text-xs leading-relaxed text-slate-800">
                    {page.text || '[No extractable text found on this page]'}
                  </pre>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
