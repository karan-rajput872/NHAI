import { useState } from 'react';
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Eye,
  FolderOpen,
  Loader2,
  RefreshCw,
  Search,
  Trash2,
} from 'lucide-react';
import type {
  DocumentListItem,
  DocumentStatus,
  DocumentType,
} from '../types/document';
import { StatusBadge } from './StatusBadge';

interface DocumentLibraryProps {
  documents: DocumentListItem[];
  totalRecords: number;
  page: number;
  pageSize: number;
  totalPages: number;
  isLoading: boolean;
  errorMessage: string | null;
  search: string;
  documentTypeFilter: DocumentType | '';
  statusFilter: DocumentStatus | '';
  onSearchChange: (value: string) => void;
  onTypeFilterChange: (value: DocumentType | '') => void;
  onStatusFilterChange: (value: DocumentStatus | '') => void;
  onPageChange: (page: number) => void;
  onRefresh: () => void;
  onSelectDocument: (documentId: string) => void;
  onDeleteDocument: (documentId: string) => Promise<void>;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function DocumentLibrary({
  documents,
  totalRecords,
  page,
  totalPages,
  isLoading,
  errorMessage,
  search,
  documentTypeFilter,
  statusFilter,
  onSearchChange,
  onTypeFilterChange,
  onStatusFilterChange,
  onPageChange,
  onRefresh,
  onSelectDocument,
  onDeleteDocument,
}: DocumentLibraryProps) {
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const handleConfirmDelete = async (documentId: string) => {
    setDeletingId(documentId);
    try {
      await onDeleteDocument(documentId);
      setConfirmDeleteId(null);
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            DPR Document Library
          </h2>
          <p className="mt-0.5 text-sm text-slate-600">
            Persistent repository of uploaded DPR volumes stored in SQLite (
            {totalRecords} total).
          </p>
        </div>

        <button
          type="button"
          onClick={onRefresh}
          disabled={isLoading}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${isLoading ? 'animate-spin' : ''}`}
          />
          Refresh
        </button>
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <div className="relative">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search by filename..."
            aria-label="Search documents by filename"
            className="w-full rounded-md border border-slate-300 bg-white py-2 pr-3 pl-9 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
          />
        </div>

        <select
          aria-label="Filter by document category"
          value={documentTypeFilter}
          onChange={(e) =>
            onTypeFilterChange(e.target.value as DocumentType | '')
          }
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
        >
          <option value="">All Categories</option>
          <option value="report">Main DPR Report</option>
          <option value="schedule">Engineering Schedule</option>
          <option value="boq">BOQ</option>
          <option value="estimate">Cost Estimate</option>
          <option value="drawing">Technical Drawing</option>
          <option value="other">Other</option>
        </select>

        <select
          aria-label="Filter by processing status"
          value={statusFilter}
          onChange={(e) =>
            onStatusFilterChange(e.target.value as DocumentStatus | '')
          }
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
        >
          <option value="">All Statuses</option>
          <option value="completed">Completed</option>
          <option value="completed_with_warnings">Completed (Warnings)</option>
          <option value="processing">Processing</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      {errorMessage && (
        <div
          role="alert"
          className="mt-4 flex items-center gap-2 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
          <span>{errorMessage}</span>
        </div>
      )}

      {isLoading && documents.length === 0 ? (
        <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span>Loading persisted documents...</span>
        </div>
      ) : documents.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-12 text-center">
          <FolderOpen className="h-9 w-9 text-slate-300" />
          <p className="mt-2 text-sm font-medium text-slate-700">
            No documents found
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Upload a DPR PDF or adjust your search and filter criteria.
          </p>
        </div>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-3 py-2.5">Filename</th>
                <th className="px-3 py-2.5">Category</th>
                <th className="px-3 py-2.5">Uploaded</th>
                <th className="px-3 py-2.5">Size</th>
                <th className="px-3 py-2.5">Pages</th>
                <th className="px-3 py-2.5">Tables</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {documents.map((doc) => {
                const isConfirming = confirmDeleteId === doc.id;
                const isDeleting = deletingId === doc.id;

                return (
                  <tr key={doc.id} className="hover:bg-slate-50">
                    <td className="max-w-xs truncate px-3 py-3 font-medium text-slate-900">
                      <button
                        type="button"
                        onClick={() => onSelectDocument(doc.id)}
                        className="text-left hover:text-blue-600 hover:underline"
                      >
                        {doc.original_filename}
                      </button>
                    </td>
                    <td className="px-3 py-3 capitalize text-slate-600">
                      {doc.document_type}
                    </td>
                    <td className="whitespace-nowrap px-3 py-3 text-xs text-slate-600">
                      {new Date(doc.uploaded_at).toLocaleString()}
                    </td>
                    <td className="whitespace-nowrap px-3 py-3 text-slate-600">
                      {formatBytes(doc.file_size_bytes)}
                    </td>
                    <td className="px-3 py-3 text-slate-700">
                      {doc.page_count}
                    </td>
                    <td className="px-3 py-3 text-slate-700">
                      {doc.table_count}
                    </td>
                    <td className="whitespace-nowrap px-3 py-3">
                      <StatusBadge status={doc.status} />
                    </td>
                    <td className="whitespace-nowrap px-3 py-3 text-right">
                      {isConfirming ? (
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={isDeleting}
                            onClick={() => void handleConfirmDelete(doc.id)}
                            className="rounded bg-rose-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-rose-700 disabled:opacity-50"
                          >
                            {isDeleting ? 'Deleting...' : 'Confirm'}
                          </button>
                          <button
                            type="button"
                            disabled={isDeleting}
                            onClick={() => setConfirmDeleteId(null)}
                            className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => onSelectDocument(doc.id)}
                            className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            Inspect
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(doc.id)}
                            aria-label={`Delete ${doc.original_filename}`}
                            className="inline-flex items-center gap-1 rounded border border-rose-200 bg-white px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Delete
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {totalPages > 1 && (
        <div className="mt-4 flex items-center justify-between border-t border-slate-200 pt-4 text-xs text-slate-600">
          <span>
            Page {page} of {totalPages}
          </span>
          <div className="inline-flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1 || isLoading}
              onClick={() => onPageChange(page - 1)}
              className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Previous
            </button>
            <button
              type="button"
              disabled={page >= totalPages || isLoading}
              onClick={() => onPageChange(page + 1)}
              className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
