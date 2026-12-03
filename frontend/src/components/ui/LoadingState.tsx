import { Loader2 } from 'lucide-react';

interface LoadingStateProps {
  label?: string;
  rows?: number;
}

export function LoadingState({
  label = 'Loading data...',
  rows = 3,
}: LoadingStateProps) {
  return (
    <section
      className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs"
      aria-busy="true"
    >
      <div className="flex items-center gap-2.5 text-sm font-medium text-slate-700">
        <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
        <span>{label}</span>
      </div>
      <div className="mt-4 space-y-2.5">
        {Array.from({ length: rows }).map((_, index) => (
          <div
            key={index}
            className="h-4 w-full rounded bg-slate-100"
          />
        ))}
      </div>
    </section>
  );
}
