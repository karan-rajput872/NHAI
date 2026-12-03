import { StatusBadge, type StatusTone } from '../ui/StatusBadge';
import type { DocumentLifecycleStatus } from '../../types/documentManagement';

interface DocumentStatusBadgeProps {
  status: DocumentLifecycleStatus;
  uploadProgressPct?: number | null;
}

const STATUS_META: Record<
  DocumentLifecycleStatus,
  { label: string; tone: StatusTone }
> = {
  uploaded: { label: 'Uploaded', tone: 'processing' },
  queued: { label: 'Queued', tone: 'queued' },
  uploading: { label: 'Uploading', tone: 'processing' },
  processing: { label: 'Processing', tone: 'processing' },
  completed: { label: 'Completed', tone: 'completed' },
  failed: { label: 'Failed', tone: 'failed' },
};

export function DocumentStatusBadge({
  status,
  uploadProgressPct,
}: DocumentStatusBadgeProps) {
  const meta = STATUS_META[status];
  const label =
    status === 'uploading' && typeof uploadProgressPct === 'number'
      ? `Uploading (${uploadProgressPct}%)`
      : meta.label;

  return <StatusBadge showDot tone={meta.tone} label={label} />;
}
