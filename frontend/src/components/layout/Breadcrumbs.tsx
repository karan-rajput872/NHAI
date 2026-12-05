import { ChevronRight } from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';

export interface BreadcrumbItem {
  label: string;
  to?: string;
}

const SEGMENT_LABELS: Record<string, string> = {
  dashboard: 'Overview',
  projects: 'DPR Projects',
  new: 'New Project',
  documents: 'Document Upload',
  extraction: 'Extraction Explorer',
  findings: 'Validation Findings',
  evidence: 'Evidence Inspector',
  comparison: 'Cross-Document Comparison',
  review: 'Review & Approval',
  reports: 'Reports & Exports',
  risks: 'Risk Intelligence',
  login: 'Sign In',
  admin: 'Admin',
  diagnostics: 'Diagnostics',
};

function buildBreadcrumbs(pathname: string): BreadcrumbItem[] {
  const segments = pathname.split('/').filter(Boolean);
  const crumbs: BreadcrumbItem[] = [{ label: 'DPR SENTRY', to: '/dashboard' }];

  if (segments.length === 0) {
    return crumbs;
  }

  let cumulativePath = '';
  segments.forEach((segment, index) => {
    cumulativePath += `/${segment}`;
    const isLast = index === segments.length - 1;
    const prev = segments[index - 1];

    let label = SEGMENT_LABELS[segment];
    if (!label) {
      if (prev === 'projects') {
        label =
          segment === 'default'
            ? 'Temporary session'
            : `Project: ${segment}`;
      } else if (prev === 'evidence') {
        label = segment === 'latest' ? 'Session Preview' : `Finding ${segment}`;
      } else {
        label = segment;
      }
    }

    crumbs.push({
      label,
      to: isLast ? undefined : cumulativePath,
    });
  });

  return crumbs;
}

interface BreadcrumbsProps {
  items?: BreadcrumbItem[];
}

export function Breadcrumbs({ items }: BreadcrumbsProps) {
  const { pathname } = useLocation();
  const crumbs = items ?? buildBreadcrumbs(pathname);

  return (
    <nav aria-label="Breadcrumb" className="mb-1.5">
      <ol className="flex flex-wrap items-center gap-1 text-xs text-slate-500">
        {crumbs.map((crumb, index) => (
          <li key={`${crumb.label}-${index}`} className="flex items-center gap-1">
            {index > 0 && <ChevronRight className="h-3.5 w-3.5 text-slate-400" />}
            {crumb.to ? (
              <Link
                to={crumb.to}
                className="font-medium text-slate-600 hover:text-blue-600"
              >
                {crumb.label}
              </Link>
            ) : (
              <span className="font-medium text-slate-900">{crumb.label}</span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}
