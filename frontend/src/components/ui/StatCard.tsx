import type { ReactNode } from 'react';

interface StatCardProps {
  label: string;
  value: string | number;
  icon?: ReactNode;
  hint?: string;
  badge?: ReactNode;
}

export function StatCard({ label, value, icon, hint, badge }: StatCardProps) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3.5 py-3 shadow-xs">
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5 text-xs font-medium text-slate-500">
          {icon}
          <span className="truncate">{label}</span>
        </div>
        {badge}
      </div>
      <p className="mt-1.5 text-lg font-semibold tracking-tight text-slate-900">
        {value}
      </p>
      {hint && (
        <p className="mt-0.5 truncate text-[11px] text-slate-500">{hint}</p>
      )}
    </div>
  );
}
