import type { ReactNode } from 'react';
import { Breadcrumbs, type BreadcrumbItem } from './layout/Breadcrumbs';
import { StatusBadge, type StatusTone } from './ui/StatusBadge';

interface PageHeaderProps {
  title: string;
  description?: string;
  badgeLabel?: string;
  badgeTone?: StatusTone;
  breadcrumbs?: BreadcrumbItem[];
  actions?: ReactNode;
}

export function PageHeader({
  title,
  description,
  badgeLabel,
  badgeTone = 'live',
  breadcrumbs,
  actions,
}: PageHeaderProps) {
  return (
    <div className="border-b border-slate-200 pb-3">
      <Breadcrumbs items={breadcrumbs} />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-lg font-semibold tracking-tight text-slate-900 sm:text-xl">
              {title}
            </h1>
            {badgeLabel && (
              <StatusBadge tone={badgeTone} label={badgeLabel} />
            )}
          </div>
          {description && (
            <p className="mt-0.5 text-xs text-slate-600 sm:text-sm">
              {description}
            </p>
          )}
        </div>
        {actions && (
          <div className="flex flex-wrap items-center gap-2">{actions}</div>
        )}
      </div>
    </div>
  );
}
