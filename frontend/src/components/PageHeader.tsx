import type { ReactNode } from 'react';
import { Breadcrumbs, type BreadcrumbItem } from './layout/Breadcrumbs';
import { StatusBadge, type StatusTone } from './ui/StatusBadge';

interface PageHeaderProps {
  title: string;
  description: string;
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
    <div className="border-b border-slate-200 pb-4">
      <Breadcrumbs items={breadcrumbs} />
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">
              {title}
            </h1>
            {badgeLabel && (
              <StatusBadge tone={badgeTone} label={badgeLabel} />
            )}
          </div>
          <p className="mt-1 text-sm text-slate-600">{description}</p>
        </div>
        {actions && <div className="flex items-center gap-2">{actions}</div>}
      </div>
    </div>
  );
}
