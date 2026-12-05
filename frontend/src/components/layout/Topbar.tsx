import { LogIn, LogOut, Menu, RefreshCw } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useDprSession } from '../../context/DprSessionContext';
import { Button } from '../ui/Button';
import { StatusBadge } from '../ui/StatusBadge';
import { ProjectSelector } from './ProjectSelector';

interface TopbarProps {
  onOpenMobileMenu: () => void;
}

export function Topbar({ onOpenMobileMenu }: TopbarProps) {
  const {
    apiStatusState,
    health,
    isCheckingHealth,
    recheckHealth,
    currentUser,
    signOut,
  } = useDprSession();

  const statusTone =
    apiStatusState === 'healthy'
      ? 'connected'
      : apiStatusState === 'checking' ||
          apiStatusState === 'unauthorized' ||
          apiStatusState === 'not_ready'
        ? 'warning'
        : 'offline';

  const statusLabel =
    apiStatusState === 'healthy'
      ? `API ${health?.version ?? 'Online'}`
      : apiStatusState === 'checking'
        ? 'Checking API'
        : apiStatusState === 'unauthorized'
          ? 'API Auth Required'
          : apiStatusState === 'not_ready'
            ? 'API Not Ready'
            : apiStatusState === 'invalid_response'
              ? 'API Invalid Response'
              : apiStatusState === 'server_error'
                ? 'API Server Error'
                : 'API Offline';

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
          tone={statusTone}
          label={statusLabel}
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

        {currentUser ? (
          <div className="flex items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-700">
            <span className="font-medium text-slate-900">
              {currentUser.full_name}
            </span>
            <span className="rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-semibold text-slate-700">
              {currentUser.role}
            </span>
            <button
              type="button"
              onClick={signOut}
              aria-label="Sign out"
              className="ml-1 inline-flex items-center gap-1 text-slate-600 hover:text-slate-900"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Sign out</span>
            </button>
          </div>
        ) : (
          <Link to="/login">
            <Button
              variant="primary"
              size="sm"
              leftIcon={<LogIn className="h-3.5 w-3.5" />}
            >
              Sign in
            </Button>
          </Link>
        )}
      </div>
    </header>
  );
}
