import { useCallback, useEffect, useState } from 'react';
import { PageHeader } from '../components/PageHeader';
import { Button } from '../components/ui/Button';
import { ErrorState } from '../components/ui/ErrorState';
import { LoadingState } from '../components/ui/LoadingState';
import { ApiHttpError } from '../services/api';
import {
  fetchAdminDiagnostics,
  type AdminDiagnosticsResponse,
} from '../services/riskService';

export function AdminDiagnosticsPage() {
  const [data, setData] = useState<AdminDiagnosticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  const loadDiagnostics = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    setForbidden(false);
    try {
      const res = await fetchAdminDiagnostics(signal);
      setData(res);
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return;
      if (err instanceof ApiHttpError && (err.statusCode === 401 || err.statusCode === 403)) {
        setForbidden(true);
        return;
      }
      setError(err instanceof Error ? err.message : 'Failed to load diagnostics.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadDiagnostics(controller.signal);
    return () => controller.abort();
  }, [loadDiagnostics]);

  if (loading) return <LoadingState label="Checking operational diagnostics..." />;

  if (forbidden) {
    return (
      <ErrorState
        title="Administrator access required"
        message="Operational diagnostics are restricted to authenticated ADMIN users."
      />
    );
  }

  if (error || !data) {
    return (
      <ErrorState
        title="Diagnostics unavailable"
        message={error ?? 'No diagnostics payload returned.'}
        onRetry={() => void loadDiagnostics()}
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <PageHeader
          title="Admin Operational Diagnostics"
          description="Secret-free runtime status for database migrations, storage, OCR, and AI integration hooks."
        />
        <Button variant="secondary" onClick={() => void loadDiagnostics()}>
          Refresh
        </Button>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm">
          <h2 className="mb-2 font-semibold text-slate-900">Database & Migrations</h2>
          <dl className="space-y-1 text-xs text-slate-700">
            <div>Dialect: <strong>{data.database.dialect}</strong></div>
            <div>Connected: <strong>{String(data.database.connected)}</strong></div>
            <div>Current Revision: <strong>{data.database.current_migration_revision ?? 'None'}</strong></div>
            <div>Expected Head: <strong>{data.database.expected_head_revision}</strong></div>
            <div>PostgreSQL Status: <strong>{data.database.postgresql_runtime_status}</strong></div>
          </dl>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm">
          <h2 className="mb-2 font-semibold text-slate-900">Storage & Integrations</h2>
          <dl className="space-y-1 text-xs text-slate-700">
            <div>Upload Storage: <strong>{data.storage.upload_dir_available ? 'Available' : 'Unavailable'}</strong></div>
            <div>Quarantine Dir: <strong>{data.storage.quarantine_dir_available ? 'Available' : 'Unavailable'}</strong></div>
            <div>Quarantined Items: <strong>{data.storage.active_quarantined_items}</strong></div>
            <div>OCR Status: <strong>{data.integrations.ocr.status}</strong></div>
            <div>AI Mode: <strong>{data.integrations.ai_provider.mode}</strong></div>
          </dl>
        </div>
      </div>
    </div>
  );
}
