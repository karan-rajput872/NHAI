import { AlertCircle, Clock3, Loader2 } from 'lucide-react';
import { Link } from 'react-router-dom';

interface PendingIntegrationPanelProps {
  featureName: string;
  requiredEndpoints: string[];
  description: string;
  isLoading?: boolean;
  errorMessage?: string | null;
  isBackendOffline?: boolean;
}

export function PendingIntegrationPanel({
  featureName,
  requiredEndpoints,
  description,
  isLoading = false,
  errorMessage = null,
  isBackendOffline = false,
}: PendingIntegrationPanelProps) {
  if (isLoading) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex items-center gap-3 text-sm text-slate-600">
          <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
          <span>Checking backend availability for {featureName}...</span>
        </div>
      </section>
    );
  }

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
      <div className="flex items-start gap-3">
        <div className="rounded-md border border-slate-200 bg-slate-100 p-2 text-slate-700">
          {isBackendOffline ? (
            <AlertCircle className="h-5 w-5 text-amber-600" />
          ) : (
            <Clock3 className="h-5 w-5 text-slate-600" />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold text-slate-900">
              {featureName} — Pending Backend API
            </h2>
            <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
              {isBackendOffline ? 'Backend Offline' : 'Awaiting Endpoint'}
            </span>
          </div>

          <p className="mt-1.5 text-sm text-slate-600">{description}</p>

          {errorMessage && (
            <p className="mt-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-xs text-slate-700">
              {errorMessage}
            </p>
          )}

          <div className="mt-4">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Required Backend Contracts
            </p>
            <ul className="mt-2 space-y-1.5">
              {requiredEndpoints.map((endpoint) => (
                <li
                  key={endpoint}
                  className="rounded border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-xs text-slate-800"
                >
                  {endpoint}
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-4 text-xs text-slate-600">
            <span>
              Available now: raw PDF text extraction & page inspection.
            </span>
            <Link
              to="/upload"
              className="font-medium text-blue-600 hover:text-blue-700 hover:underline"
            >
              Open Document Upload &rarr;
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}
