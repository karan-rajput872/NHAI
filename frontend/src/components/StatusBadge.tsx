import type { DocumentStatus } from '../types/document';

const STATUS_STYLES: Record<DocumentStatus, string> = {
  completed: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  completed_with_warnings: 'border-amber-200 bg-amber-50 text-amber-800',
  processing: 'border-blue-200 bg-blue-50 text-blue-800',
  uploaded: 'border-slate-200 bg-slate-100 text-slate-700',
  failed: 'border-rose-200 bg-rose-50 text-rose-800',
};

const STATUS_LABELS: Record<DocumentStatus, string> = {
  completed: 'Completed',
  completed_with_warnings: 'Completed (Warnings)',
  processing: 'Processing',
  uploaded: 'Uploaded',
  failed: 'Failed',
};

export function StatusBadge({ status }: { status: DocumentStatus }) {
  const style = STATUS_STYLES[status] ?? STATUS_STYLES.uploaded;
  const label = STATUS_LABELS[status] ?? status;
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium ${style}`}
    >
      {label}
    </span>
  );
}
