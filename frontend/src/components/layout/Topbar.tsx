import { Menu, RefreshCw } from 'lucide-react';
import { useDprSession } from '../../context/DprSessionContext';
import { Button } from '../ui/Button';
import { StatusBadge } from '../ui/StatusBadge';
import { ProjectSelector } from './ProjectSelector';

interface TopbarProps {
  onOpenMobileMenu: () => void;
}

export function Topbar({ onOpenMobileMenu }: TopbarProps) {
  const { backendOnline, health, isCheckingHealth, recheckHealth } =
    useDprSession();

  return (
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="rounded-md border border-slate-300 bg-white p-1.5 text-slate-700 hover:bg-slate-50 lg:hidden"
        >
          <Menu className="h-5 w-5" />
        </button>

        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-semibold tracking-tight text-slate-900 sm:text-base">
              DPR SENTRY
            </span>
            <span className="hidden text-slate-300 sm:inline">|</span>
            <span className="hidden text-xs font-medium text-slate-600 sm:inline">
              NHAI Highway DPR Appraisal Platform
            </span>
          </div>
          <p className="text-[11px] text-slate-500">
            NHAI Innovation Hackathon 8.0
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2.5">
        <ProjectSelector />

        <StatusBadge
          showDot
          tone={
            backendOnline === true
              ? 'connected'
              : backendOnline === false
                ? 'offline'
                : 'warning'
          }
          label={
            backendOnline === true
              ? `API ${health?.version ?? 'Online'}`
              : backendOnline === false
                ? 'API Offline'
                : 'Checking API'
          }
        />

        <Button
          variant="secondary"
          size="sm"
          loading={isCheckingHealth}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
          onClick={() => void recheckHealth()}
        >
          {isCheckingHealth ? 'Checking...' : 'Check Health'}
        </Button>
      </div>
    </header>
  );
}
