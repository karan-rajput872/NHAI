import { ClipboardCheck } from 'lucide-react';

export function ValidationPlaceholder() {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
      <div className="flex items-start gap-3">
        <div className="rounded-md bg-slate-100 p-2 text-slate-600">
          <ClipboardCheck className="h-5 w-5" />
        </div>
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Engineering Validation Results
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Cross-document consistency checks, IRC/NHAI compliance rule
            evaluation, and structured evidence reports will appear here in
            subsequent implementation phases.
          </p>
          <p className="mt-3 inline-block rounded bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
            Status: Foundation phase — validation engine not yet enabled
          </p>
        </div>
      </div>
    </section>
  );
}
