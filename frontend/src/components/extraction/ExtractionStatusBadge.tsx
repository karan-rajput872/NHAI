import { StatusBadge, type StatusTone } from '../ui/StatusBadge';
import type { ExtractionStatus } from '../../types/extraction';

interface ExtractionStatusBadgeProps {
  status: ExtractionStatus;
}

const STATUS_MAP: Record<
  ExtractionStatus,
  { label: string; tone: StatusTone }
> = {
  extracted: { label: 'Extracted', tone: 'completed' },
  partial: { label: 'Partial', tone: 'warning' },
  pending: { label: 'Pending', tone: 'pending' },
  failed: { label: 'Failed', tone: 'failed' },
  unverified: { label: 'Unverified', tone: 'processing' },
};

export function ExtractionStatusBadge({ status }: ExtractionStatusBadgeProps) {
  const meta = STATUS_MAP[status];
  return <StatusBadge showDot tone={meta.tone} label={meta.label} />;
}
