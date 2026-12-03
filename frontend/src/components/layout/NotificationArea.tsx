import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';
import { useDprSession } from '../../context/DprSessionContext';

export function NotificationArea() {
  const { backendOnline, healthError, notifications, dismissNotification } =
    useDprSession();

  if (backendOnline !== false && notifications.length === 0) {
    return null;
  }

  return (
    <div className="space-y-2.5" aria-live="polite">
      {backendOnline === false && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <div className="min-w-0 flex-1">
            <p className="font-medium">Backend API is unreachable</p>
            <p className="mt-0.5 text-xs text-amber-800">
              {healthError || 'Ensure the FastAPI backend service is running.'}
            </p>
          </div>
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
            className={`flex items-start justify-between gap-3 rounded-md border px-4 py-2.5 text-xs ${toneClasses}`}
          >
            <div className="flex items-start gap-2">
              <Icon className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                <p className="font-semibold">{note.title}</p>
                <p className="mt-0.5">{note.message}</p>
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
