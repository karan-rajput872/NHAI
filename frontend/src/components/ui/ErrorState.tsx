import { AlertCircle, Clock3, RefreshCw } from 'lucide-react';
import { Button } from './Button';

interface ErrorStateProps {
  title: string;
  message: string;
  isPendingBackend?: boolean;
  requiredEndpoints?: string[];
  onRetry?: () => void;
}

export function ErrorState({
  title,
  message,
  isPendingBackend = false,
  requiredEndpoints = [],
  onRetry,
}: ErrorStateProps) {
  return (
    <section
      role="alert"
      className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs"
    >
      <div className="flex items-start gap-3">
        <div
          className={`rounded-md border p-2 ${
            isPendingBackend
              ? 'border-slate-200 bg-slate-100 text-slate-600'
              : 'border-rose-200 bg-rose-50 text-rose-600'
          }`}
        >
          {isPendingBackend ? (
            <Clock3 className="h-5 w-5" />
          ) : (
            <AlertCircle className="h-5 w-5" />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
          <p className="mt-1 text-xs leading-relaxed text-slate-600">
            {message}
          </p>

          {requiredEndpoints.length > 0 && (
            <div className="mt-3 space-y-1">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                Required Backend Contracts
              </p>
              {requiredEndpoints.map((ep) => (
                <div
                  key={ep}
                  className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-xs text-slate-700"
                >
                  {ep}
                </div>
              ))}
            </div>
          )}

          {onRetry && (
            <div className="mt-4">
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                onClick={onRetry}
              >
                Retry
              </Button>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
