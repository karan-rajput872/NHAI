import { AlertTriangle, ArrowLeft, LayoutDashboard } from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';
import { Button } from '../components/ui';

export function NotFoundPage() {
  const { pathname } = useLocation();

  return (
    <section className="flex flex-col items-center justify-center rounded-lg border border-slate-200 bg-white px-6 py-14 text-center shadow-xs">
      <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-amber-700">
        <AlertTriangle className="h-6 w-6" />
      </div>
      <p className="mt-4 text-xs font-semibold uppercase tracking-wider text-slate-500">
        HTTP 404
      </p>
      <h1 className="mt-1 text-xl font-semibold text-slate-900">
        Workspace Route Not Found
      </h1>
      <p className="mt-2 max-w-md text-sm text-slate-600">
        The path{' '}
        <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-800">
          {pathname}
        </code>{' '}
        does not match any DPR SENTRY module.
      </p>
      <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
        <Link to="/dashboard">
          <Button
            variant="primary"
            size="md"
            leftIcon={<LayoutDashboard className="h-4 w-4" />}
          >
            Go to Overview
          </Button>
        </Link>
        <Link to="/projects">
          <Button
            variant="secondary"
            size="md"
            leftIcon={<ArrowLeft className="h-4 w-4" />}
          >
            Browse DPR Projects
          </Button>
        </Link>
      </div>
    </section>
  );
}
