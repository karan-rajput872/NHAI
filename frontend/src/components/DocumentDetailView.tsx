import { useEffect, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  FileText,
  Hash,
  Loader2,
  Table2,
  Trash2,
} from 'lucide-react';
import { fetchDocumentDetail } from '../services/api';
import type { DocumentDetailResponse } from '../types/document';
import { PageTextViewer } from './PageTextViewer';
import { StatusBadge } from './StatusBadge';
import { TableViewer } from './TableViewer';

interface DocumentDetailViewProps {
  documentId: string;
  onBack: () => void;
  onDelete: (documentId: string) => Promise<void>;
}

export function DocumentDetailView({
  documentId,
  onBack,
  onDelete,
}: DocumentDetailViewProps) {
  const [detail, setDetail] = useState<DocumentDetailResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'pages' | 'tables'>('pages');
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const loadDetail = async () => {
      setIsLoading(true);
      setErrorMessage(null);
      setConfirmDelete(false);
      try {
        const res = await fetchDocumentDetail(documentId);
        if (!cancelled) {
          setDetail(res);
        }
      } catch (err) {
        if (!cancelled) {
          setDetail(null);
          setErrorMessage(
            err instanceof Error
              ? err.message
              : 'Failed to load document details.',
          );
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    };

    void loadDetail();
    return () => {
      cancelled = true;
    };
  }, [documentId]);

  const handleDelete = async () => {
    setIsDeleting(true);
    try {
      await onDelete(documentId);
    } finally {
      setIsDeleting(false);
    }
  };

  if (isLoading) {
    return (
      <section className="flex items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white py-16 text-sm text-slate-500 shadow-xs">
        <Loader2 className="h-4 w-4 animate-spin" />
        <span>Loading document details...</span>
      </section>
    );
  }

  if (errorMessage || !detail) {
    return (
      <section className="space-y-4 rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Document Library
        </button>
        <div
          role="alert"
          className="flex items-center gap-2 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
          <span>{errorMessage || 'Document not found.'}</span>
        </div>
      </section>
    );
  }

  const warnings = detail.extraction_summary?.warnings ?? [];

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 pb-4">
          <div>
            <button
              type="button"
              onClick={onBack}
              className="mb-2 inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:underline"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Document Library
            </button>
            <div className="flex flex-wrap items-center gap-3">
              <h2 className="text-lg font-semibold text-slate-900">
                {detail.original_filename}
              </h2>
              <StatusBadge status={detail.status} />
            </div>
            <p className="mt-1 text-xs text-slate-500">
              ID: {detail.id} • Category:{' '}
              <span className="capitalize">{detail.document_type}</span> •
              Uploaded: {new Date(detail.uploaded_at).toLocaleString()}
            </p>
          </div>

          <div>
            {confirmDelete ? (
              <div className="inline-flex items-center gap-2">
                <button
                  type="button"
                  disabled={isDeleting}
                  onClick={() => void handleDelete()}
                  className="rounded-md bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-700 disabled:opacity-50"
                >
                  {isDeleting ? 'Deleting...' : 'Confirm Delete'}
                </button>
                <button
                  type="button"
                  disabled={isDeleting}
                  onClick={() => setConfirmDelete(false)}
                  className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmDelete(true)}
                className="inline-flex items-center gap-1.5 rounded-md border border-rose-200 bg-white px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete Document
              </button>
            )}
          </div>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-4">
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <FileText className="h-4 w-4" />
              <span>File Size</span>
            </div>
            <p className="mt-1 text-sm font-semibold text-slate-900">
              {(detail.file_size_bytes / 1024).toFixed(1)} KB
            </p>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <BookOpen className="h-4 w-4" />
              <span>Pages</span>
            </div>
            <p className="mt-1 text-sm font-semibold text-slate-900">
              {detail.page_count}
            </p>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <Hash className="h-4 w-4" />
              <span>Characters</span>
            </div>
            <p className="mt-1 text-sm font-semibold text-slate-900">
              {detail.total_characters.toLocaleString()}
            </p>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <Table2 className="h-4 w-4" />
              <span>Tables Extracted</span>
            </div>
            <p className="mt-1 text-sm font-semibold text-slate-900">
              {detail.table_count}
            </p>
          </div>
        </div>

        {warnings.length > 0 && (
          <div className="mt-4 rounded-md border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900">
            <div className="flex items-center gap-2 font-semibold">
              <AlertTriangle className="h-4 w-4 text-amber-600" />
              <span>Processing Warnings ({warnings.length})</span>
            </div>
            <ul className="mt-1.5 list-disc space-y-1 pl-5">
              {warnings.map((w, idx) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
          </div>
        )}
      </section>

      <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
        <div className="mb-4 flex gap-2 border-b border-slate-200 pb-3">
          <button
            type="button"
            onClick={() => setActiveTab('pages')}
            className={`rounded-md px-3.5 py-1.5 text-xs font-medium ${
              activeTab === 'pages'
                ? 'bg-blue-600 text-white'
                : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
            }`}
          >
            Page Text Viewer ({detail.page_count})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('tables')}
            className={`rounded-md px-3.5 py-1.5 text-xs font-medium ${
              activeTab === 'tables'
                ? 'bg-blue-600 text-white'
                : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
            }`}
          >
            Extracted Tables ({detail.table_count})
          </button>
        </div>

        {activeTab === 'pages' ? (
          <PageTextViewer
            documentId={detail.id}
            pageCount={detail.page_count}
          />
        ) : (
          <TableViewer documentId={detail.id} pageCount={detail.page_count} />
        )}
      </section>
    </div>
  );
}
