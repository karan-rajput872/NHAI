export type StatusTone =
  | 'live'
  | 'connected'
  | 'completed'
  | 'pending'
  | 'queued'
  | 'processing'
  | 'offline'
  | 'failed'
  | 'warning';

interface StatusBadgeProps {
  tone: StatusTone;
  label: string;
  showDot?: boolean;
}

const TONE_CLASSES: Record<StatusTone, string> = {
  live: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  connected: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  completed: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  pending: 'border-slate-300 bg-slate-100 text-slate-700',
  queued: 'border-slate-300 bg-slate-100 text-slate-700',
  processing: 'border-blue-200 bg-blue-50 text-blue-800',
  offline: 'border-rose-200 bg-rose-50 text-rose-800',
  failed: 'border-rose-200 bg-rose-50 text-rose-800',
  warning: 'border-amber-200 bg-amber-50 text-amber-800',
};

const DOT_CLASSES: Record<StatusTone, string> = {
  live: 'bg-emerald-500',
  connected: 'bg-emerald-500',
  completed: 'bg-emerald-500',
  pending: 'bg-slate-400',
  queued: 'bg-slate-400',
  processing: 'bg-blue-500',
  offline: 'bg-rose-500',
  failed: 'bg-rose-500',
  warning: 'bg-amber-500',
};

export function StatusBadge({
  tone,
  label,
  showDot = false,
}: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]}`}
    >
      {showDot && (
        <span className={`h-1.5 w-1.5 rounded-full ${DOT_CLASSES[tone]}`} />
      )}
      {label}
    </span>
  );
}
