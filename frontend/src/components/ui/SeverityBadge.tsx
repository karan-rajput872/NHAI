import type { ValidationSeverity } from '../../types/dpr';

interface SeverityBadgeProps {
  severity: ValidationSeverity;
}

const SEVERITY_CONFIG: Record<
  ValidationSeverity,
  { label: string; classes: string }
> = {
  critical: {
    label: 'Critical',
    classes: 'border-rose-300 bg-rose-50 text-rose-800',
  },
  high: {
    label: 'High',
    classes: 'border-orange-300 bg-orange-50 text-orange-800',
  },
  medium: {
    label: 'Medium',
    classes: 'border-amber-300 bg-amber-50 text-amber-800',
  },
  low: {
    label: 'Low',
    classes: 'border-sky-300 bg-sky-50 text-sky-800',
  },
};

export function SeverityBadge({ severity }: SeverityBadgeProps) {
  const cfg = SEVERITY_CONFIG[severity];
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-semibold uppercase tracking-wide ${cfg.classes}`}
    >
      {cfg.label}
    </span>
  );
}
