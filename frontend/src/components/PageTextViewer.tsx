import { useEffect, useState } from 'react';
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  FileWarning,
  Loader2,
} from 'lucide-react';
import { fetchPageText } from '../services/api';
import type { PageDetailResponse } from '../types/document';

interface PageTextViewerProps {
  documentId: string;
  pageCount: number;
}

export function PageTextViewer({
  documentId,
  pageCount,
}: PageTextViewerProps) {
  const [currentPage, setCurrentPage] = useState(1);
  const [pageData, setPageData] = useState<PageDetailResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    setCurrentPage(1);
  }, [documentId]);

  useEffect(() => {
    if (pageCount <= 0) return;
    let cancelled = false;

    const loadPage = async () => {
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const data = await fetchPageText(documentId, currentPage);
        if (!cancelled) {
          setPageData(data);
        }
      } catch (err) {
        if (!cancelled) {
          setPageData(null);
          setErrorMessage(
            err instanceof Error ? err.message : 'Failed to load page text.',
          );
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    };

    void loadPage();
    return () => {
      cancelled = true;
    };
  }, [documentId, currentPage, pageCount]);

  if (pageCount === 0) {
    return (
      <p className="py-6 text-sm text-slate-500">
        This document has no pages available.
      </p>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 px-4 py-2.5">
        <div className="flex items-center gap-2 text-xs text-slate-700">
          <span className="font-medium">
            Page {currentPage} of {pageCount}
          </span>
          {pageData && (
            <span className="text-slate-500">
              • {pageData.char_count.toLocaleString()} characters • Method:{' '}
              {pageData.extraction_method}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={currentPage <= 1 || isLoading}
            onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
            className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            Prev
          </button>

          <select
            aria-label="Jump to page"
            value={currentPage}
            disabled={isLoading}
            onChange={(e) => setCurrentPage(Number(e.target.value))}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-800"
          >
            {Array.from({ length: pageCount }, (_, i) => i + 1).map((num) => (
              <option key={num} value={num}>
                Page {num}
              </option>
            ))}
          </select>

          <button
            type="button"
            disabled={currentPage >= pageCount || isLoading}
            onClick={() => setCurrentPage((p) => Math.min(pageCount, p + 1))}
            className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-40"
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span>Loading page {currentPage}...</span>
        </div>
      ) : errorMessage ? (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
          <span>{errorMessage}</span>
        </div>
      ) : pageData ? (
        <div className="space-y-3">
          {pageData.needs_ocr && (
            <div className="flex items-center gap-2 rounded-md border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900">
              <FileWarning className="h-4 w-4 shrink-0 text-amber-600" />
              <span>
                This page contains embedded images with no extractable text and
                may be a scanned page requiring OCR (OCR was not performed).
              </span>
            </div>
          )}

          {pageData.is_empty_text ? (
            <div className="rounded-md border border-slate-200 bg-slate-50 px-4 py-8 text-center text-sm text-slate-500">
              No extractable text found on Page {pageData.page_number}.
            </div>
          ) : (
            <pre className="max-h-[520px] overflow-auto whitespace-pre-wrap break-words rounded-md border border-slate-200 bg-slate-50 p-4 font-mono text-xs leading-relaxed text-slate-800">
              {pageData.extracted_text}
            </pre>
          )}
        </div>
      ) : null}
    </div>
  );
}
