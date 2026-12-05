import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Info,
  RefreshCw,
  X,
} from 'lucide-react';
import { useDprSession } from '../../context/DprSessionContext';
import { API_BASE_URL, type ApiHealthState } from '../../services/api';

const COMPACT_ALERT_MESSAGES: Record<ApiHealthState, string> = {
  checking: 'Checking backend connection',
  healthy: 'Backend connection active',
  unconfigured: 'Backend API URL is not configured',
  unauthorized: 'Authentication required',
  not_ready: 'Backend service temporarily unavailable',
  invalid_response: 'Backend returned an invalid response (HTML instead of JSON)',
  server_error: 'Backend API server error',
  cors_error: 'Backend blocked cross-origin (CORS) request',
  unreachable: 'Backend connection unavailable',
};

export function NotificationArea() {
  const {
    backendOnline,
    apiStatusState,
    healthError,
    isCheckingHealth,
    recheckHealth,
    notifications,
    dismissNotification,
  } = useDprSession();

  const [alertDismissed, setAlertDismissed] = useState(false);
  const [detailsOpen, setDetailsOpen] = useState(false);

  // Reset dismissal when backend status recovers or transitions to a new failure state.
  useEffect(() => {
    if (backendOnline !== false) {
      setAlertDismissed(false);
      setDetailsOpen(false);
    }
  }, [backendOnline, apiStatusState]);

  const showBackendAlert = backendOnline === false && !alertDismissed;

  if (!showBackendAlert && notifications.length === 0) {
    return null;
  }

  const summaryMessage =
    COMPACT_ALERT_MESSAGES[apiStatusState] ?? 'Backend connection unavailable';

  const handleRetry = () => {
    setAlertDismissed(false);
    void recheckHealth();
  };

  return (
    <div className="space-y-2" aria-live="polite">
      {showBackendAlert && (
        <div
          role="alert"
          className="rounded-md border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-950"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
              <span className="font-medium">{summaryMessage}</span>
              <span className="hidden text-amber-700 sm:inline">—</span>
              <button
                type="button"
                onClick={handleRetry}
                disabled={isCheckingHealth}
                className="inline-flex items-center gap-1 font-semibold text-blue-700 hover:underline disabled:opacity-50"
              >
                <RefreshCw
                  className={`h-3 w-3 ${isCheckingHealth ? 'animate-spin' : ''}`}
                />
                <span>{isCheckingHealth ? 'Retrying...' : 'Retry'}</span>
              </button>
            </div>

            <div className="flex items-center gap-2">
              {healthError && (
                <button
                  type="button"
                  onClick={() => setDetailsOpen((prev) => !prev)}
                  aria-expanded={detailsOpen}
                  className="inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[11px] font-medium text-amber-800 hover:bg-amber-100"
                >
                  <span>Diagnostics</span>
                  {detailsOpen ? (
                    <ChevronUp className="h-3 w-3" />
                  ) : (
                    <ChevronDown className="h-3 w-3" />
                  )}
                </button>
              )}
              <button
                type="button"
                onClick={() => setAlertDismissed(true)}
                aria-label="Dismiss backend alert"
                className="rounded p-0.5 text-amber-700 hover:bg-amber-100"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {detailsOpen && healthError && (
            <div className="mt-2 border-t border-amber-200/80 pt-2 text-[11px] text-amber-900">
              <p className="break-words">{healthError}</p>
              <p className="mt-1 font-mono text-[10px] text-amber-800">
                API Target: {API_BASE_URL || '(unset)'}
              </p>
            </div>
          )}
        </div>
      )}

      {notifications.map((note) => {
        const toneClasses =
          note.tone === 'success'
            ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
            : note.tone === 'error'
              ? 'border-rose-200 bg-rose-50 text-rose-900'
              : note.tone === 'warning'
                ? 'border-amber-200 bg-amber-50 text-amber-900'
                : 'border-blue-200 bg-blue-50 text-blue-900';

        const Icon =
          note.tone === 'success'
            ? CheckCircle2
            : note.tone === 'warning' || note.tone === 'error'
              ? AlertTriangle
              : Info;

        return (
          <div
            key={note.id}
            role="status"
            className={`flex items-start justify-between gap-3 rounded-md border px-3.5 py-2 text-xs ${toneClasses}`}
          >
            <div className="flex items-start gap-2">
              <Icon className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <div>
                <span className="font-semibold">{note.title}: </span>
                <span>{note.message}</span>
              </div>
            </div>
            <button
              type="button"
              onClick={() => dismissNotification(note.id)}
              aria-label="Dismiss notification"
              className="rounded p-0.5 opacity-70 hover:opacity-100"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
