import { LogIn, LogOut, Menu, RefreshCw } from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';
import { DEMO_GUEST_MODE } from '../../config/demoMode';
import { useDprSession } from '../../context/DprSessionContext';
import { ProjectSelector } from './ProjectSelector';

interface TopbarProps {
  onOpenMobileMenu: () => void;
}

export function Topbar({ onOpenMobileMenu }: TopbarProps) {
  const location = useLocation();
  const {
    apiStatusState,
    health,
    isCheckingHealth,
    recheckHealth,
    currentUser,
    isAuthLoading,
    authError,
    isRegisteredUser,
    signOut,
  } = useDprSession();

  const dotClass =
    apiStatusState === 'healthy'
      ? 'bg-emerald-500'
      : apiStatusState === 'checking' ||
          apiStatusState === 'unauthorized' ||
          apiStatusState === 'not_ready'
        ? 'bg-amber-500'
        : 'bg-rose-500';

  const statusLabel =
    apiStatusState === 'healthy'
      ? `API ${health?.version ?? 'Online'}`
      : apiStatusState === 'checking'
        ? 'Checking'
        : apiStatusState === 'unconfigured'
          ? 'Unconfigured'
          : apiStatusState === 'unauthorized'
            ? 'Auth Required'
            : apiStatusState === 'not_ready'
              ? 'Unavailable'
              : apiStatusState === 'invalid_response'
                ? 'Invalid API'
                : apiStatusState === 'cors_error'
                  ? 'CORS Blocked'
                  : apiStatusState === 'server_error'
                    ? 'Server Error'
                    : 'Offline';

  return (
    <header className="flex flex-wrap items-center justify-between gap-2.5 border-b border-slate-200 bg-white px-4 py-2.5 sm:px-5">
      <div className="flex min-w-0 items-center gap-2.5">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="rounded-md border border-slate-300 bg-white p-1.5 text-slate-700 hover:bg-slate-50 lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="flex items-center gap-2">
          <span className="text-sm font-semibold tracking-tight text-slate-900 lg:hidden">
            DPR SENTRY
          </span>
          <span className="hidden text-xs font-medium text-slate-500 lg:inline">
            NHAI Engineering Appraisal Workspace
          </span>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <ProjectSelector />

        <div
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-xs text-slate-700"
          title={`Backend API status: ${statusLabel}`}
        >
          <span className={`h-2 w-2 rounded-full ${dotClass}`} />
          <span className="font-medium">{statusLabel}</span>
          <button
            type="button"
            onClick={() => void recheckHealth()}
            disabled={isCheckingHealth}
            aria-label="Refresh backend connection status"
            title="Refresh backend status"
            className="ml-0.5 rounded p-0.5 text-slate-400 hover:bg-slate-200/70 hover:text-slate-700 disabled:opacity-50"
          >
            <RefreshCw
              className={`h-3 w-3 ${isCheckingHealth ? 'animate-spin' : ''}`}
            />
          </button>
        </div>

        {isRegisteredUser && currentUser ? (
          <div className="flex items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-700">
            <Link
              to="/account"
              className="max-w-[120px] truncate font-medium text-slate-900 hover:text-blue-600 hover:underline"
              title="Account Settings"
            >
              {currentUser.full_name || currentUser.email}
            </Link>
            <span className="hidden rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-semibold text-slate-700 sm:inline">
              {currentUser.role}
            </span>
            <button
              type="button"
              onClick={signOut}
              aria-label="Sign out"
              title="Sign out"
              className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-slate-600 hover:bg-slate-200/70 hover:text-slate-900"
            >
              <LogOut className="h-3 w-3" />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        ) : DEMO_GUEST_MODE ? (
          <div className="flex items-center gap-1.5">
            <span
              className={`rounded-md border px-2.5 py-1 text-[11px] font-medium ${
                currentUser
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                  : !isAuthLoading && authError
                    ? 'border-rose-200 bg-rose-50 text-rose-700'
                    : 'border-slate-200 bg-slate-50 text-slate-700'
              }`}
            >
              {currentUser
                ? 'Demo Guest Workspace'
                : !isAuthLoading && authError
                  ? 'Guest Unavailable'
                  : 'Connecting Guest...'}
            </span>
          </div>
        ) : (
          <div className="flex items-center gap-1.5">
            {currentUser && (
              <span className="hidden rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-600 md:inline">
                Guest Workspace
              </span>
            )}
            <Link
              to="/login"
              state={{ from: location.pathname }}
              className="inline-flex items-center gap-1.5 rounded-md border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100"
            >
              <LogIn className="h-3.5 w-3.5" />
              <span>Sign in</span>
            </Link>
            <Link
              to="/register"
              className="hidden items-center rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 sm:inline-flex"
            >
              Create Account
            </Link>
          </div>
        )}
      </div>
    </header>
  );
}
