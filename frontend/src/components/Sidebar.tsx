import {
  CheckSquare,
  ClipboardCheck,
  Database,
  FileOutput,
  FileSearch,
  FileUp,
  FolderKanban,
  GitCompare,
  LayoutDashboard,
  ShieldCheck,
  X,
} from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { useDprSession } from '../context/DprSessionContext';

interface SidebarProps {
  backendOnline: boolean | null;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  live?: boolean;
  end?: boolean;
}

interface NavGroup {
  heading: string;
  items: NavItem[];
}

export function Sidebar({
  backendOnline,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const { activeProjectId } = useDprSession();
  const projectBase = `/projects/${activeProjectId}`;

  const navGroups: NavGroup[] = [
    {
      heading: 'Workspace',
      items: [
        {
          to: '/dashboard',
          label: 'Overview',
          icon: LayoutDashboard,
          live: true,
          end: true,
        },
        {
          to: '/projects',
          label: 'DPR Projects',
          icon: FolderKanban,
          end: true,
        },
      ],
    },
    {
      heading: 'Ingestion & Extraction',
      items: [
        {
          to: `${projectBase}/documents`,
          label: 'Document Upload',
          icon: FileUp,
          live: true,
        },
        {
          to: `${projectBase}/extraction`,
          label: 'Extraction Explorer',
          icon: Database,
        },
      ],
    },
    {
      heading: 'Validation & Evidence',
      items: [
        {
          to: `${projectBase}/findings`,
          label: 'Validation Findings',
          icon: ClipboardCheck,
        },
        {
          to: `${projectBase}/evidence/latest`,
          label: 'Evidence Inspector',
          icon: FileSearch,
        },
        {
          to: `${projectBase}/comparison`,
          label: 'Cross-Document Comparison',
          icon: GitCompare,
        },
      ],
    },
    {
      heading: 'Decision & Output',
      items: [
        {
          to: `${projectBase}/review`,
          label: 'Review & Approval',
          icon: CheckSquare,
        },
        {
          to: `${projectBase}/reports`,
          label: 'Reports & Exports',
          icon: FileOutput,
        },
        {
          to: `${projectBase}/risks`,
          label: 'Risk Intelligence',
          icon: ShieldCheck,
          live: true,
        },
      ],
    },
    {
      heading: 'Operations & Auth',
      items: [
        {
          to: '/login',
          label: 'Sign In',
          icon: ShieldCheck,
          live: true,
        },
        {
          to: '/admin/diagnostics',
          label: 'Admin Diagnostics',
          icon: Database,
          live: true,
        },
      ],
    },
  ];

  const sidebarContent = (
    <div className="flex h-full w-64 flex-col border-r border-slate-800 bg-slate-900 text-slate-100">
      <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-blue-600 text-white">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-wider text-white">
              DPR SENTRY
            </p>
            <p className="text-xs text-slate-400">NHAI Appraisal Console</p>
          </div>
        </div>

        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="border-b border-slate-800 px-4 py-2.5 text-xs">
        <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
          Active Context
        </p>
        <NavLink
          to={projectBase}
          onClick={onCloseMobile}
          className="mt-0.5 block truncate font-medium text-blue-300 hover:text-blue-200"
        >
          {activeProjectId === 'default'
            ? 'Temporary Session (In-Memory)'
            : `Project: ${activeProjectId}`}
        </NavLink>
        {activeProjectId === 'default' && (
          <p className="mt-0.5 text-[10px] text-slate-400">
            Not persisted &middot; Projects API pending
          </p>
        )}
      </div>

      <nav
        className="flex-1 space-y-5 overflow-y-auto px-3 py-4"
        aria-label="Primary"
      >
        {navGroups.map((group) => (
          <div key={group.heading}>
            <p className="mb-1.5 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              {group.heading}
            </p>
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.end}
                    onClick={onCloseMobile}
                    className={({ isActive }) =>
                      `flex items-center justify-between gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                        isActive
                          ? 'bg-blue-600 text-white'
                          : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                      }`
                    }
                  >
                    <span className="flex min-w-0 items-center gap-2.5">
                      <Icon className="h-4 w-4 shrink-0" />
                      <span className="truncate">{item.label}</span>
                    </span>
                    {!item.live && (
                      <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium text-slate-400">
                        API
                      </span>
                    )}
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t border-slate-800 px-4 py-3.5 text-xs">
        <div className="flex items-center justify-between text-slate-400">
          <span>API Service</span>
          <span className="flex items-center gap-1.5 font-medium text-slate-200">
            <span
              className={`h-2 w-2 rounded-full ${
                backendOnline === true
                  ? 'bg-emerald-400'
                  : backendOnline === false
                    ? 'bg-rose-400'
                    : 'bg-amber-400'
              }`}
            />
            {backendOnline === true
              ? 'Connected'
              : backendOnline === false
                ? 'Offline'
                : 'Checking'}
          </span>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden shrink-0 lg:block">{sidebarContent}</aside>

      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Mobile navigation"
        >
          <div
            className="fixed inset-0 bg-slate-950/60"
            onClick={onCloseMobile}
          />
          <div className="relative z-50 flex h-full">{sidebarContent}</div>
        </div>
      )}
    </>
  );
}
