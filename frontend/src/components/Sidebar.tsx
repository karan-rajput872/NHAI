import {
  Activity,
  CheckSquare,
  ClipboardCheck,
  Database,
  FileOutput,
  FileSearch,
  FileUp,
  FolderKanban,
  GitCompare,
  Info,
  LayoutDashboard,
  LogIn,
  ShieldAlert,
  ShieldCheck,
  User,
  UserPlus,
  X,
} from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { DEMO_GUEST_MODE } from '../config/demoMode';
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
  const { activeProjectId, isRegisteredUser } = useDprSession();
  const projectBase = `/projects/${activeProjectId}`;

  const navGroups: NavGroup[] = [
    {
      heading: 'Workspace',
      items: [
        {
          to: '/dashboard',
          label: 'Overview',
          icon: LayoutDashboard,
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
      heading: 'Document Intelligence',
      items: [
        {
          to: `${projectBase}/documents`,
          label: 'Document Upload',
          icon: FileUp,
        },
        {
          to: `${projectBase}/extraction`,
          label: 'Extraction Explorer',
          icon: Database,
        },
      ],
    },
    {
      heading: 'Technical Appraisal',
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
      heading: 'Decision & Reporting',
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
          icon: ShieldAlert,
        },
      ],
    },
    {
      heading: 'Account & System',
      items: [
        ...(isRegisteredUser
          ? [
            {
              to: '/account',
              label: 'Account Settings',
              icon: User,
            },
          ]
          : DEMO_GUEST_MODE
            ? []
            : [
              {
                to: '/login',
                label: 'Sign In',
                icon: LogIn,
              },
              {
                to: '/register',
                label: 'Create Account',
                icon: UserPlus,
              },
            ]),
        {
          to: '/admin/diagnostics',
          label: 'Admin Diagnostics',
          icon: Activity,
        },
      ],
    },
  ];

  const sidebarContent = (
    <div className="flex h-full w-60 flex-col border-r border-slate-800 bg-slate-900 text-slate-100">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3.5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-blue-600 text-white">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-wider text-white">
              DPR SENTRY
            </p>
            <p className="text-[11px] text-slate-400">NHAI Appraisal</p>
          </div>
        </div>

        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="border-b border-slate-800 px-4 py-2 text-xs">
        <div className="flex items-center justify-between gap-1.5">
          <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Workspace
          </span>
          {activeProjectId === 'default' && (
            <span
              title="Guest workspace keeps ad-hoc PDFs in browser memory until you create or select a DPR project for persisted backend storage."
              className="text-slate-400 hover:text-slate-200"
            >
              <Info className="h-3 w-3" />
            </span>
          )}
        </div>
        <NavLink
          to={projectBase}
          onClick={onCloseMobile}
          title={
            activeProjectId === 'default'
              ? 'Temporary session (in-memory only until signed in)'
              : `Project ${activeProjectId}`
          }
          className="mt-0.5 block truncate font-medium text-blue-300 hover:text-blue-200"
        >
          {activeProjectId === 'default'
            ? 'Temporary session'
            : `Project: ${activeProjectId}`}
        </NavLink>
      </div>

      <nav
        className="flex-1 space-y-4 overflow-y-auto px-2.5 py-3"
        aria-label="Primary"
      >
        {navGroups.map((group) => (
          <div key={group.heading}>
            <p className="mb-1 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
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
                    title={item.label}
                    onClick={onCloseMobile}
                    className={({ isActive }) =>
                      `flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-[13px] font-medium transition-colors ${isActive
                        ? 'bg-blue-600 text-white'
                        : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                      }`
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t border-slate-800 px-4 py-2.5 text-[11px]">
        <div className="flex items-center justify-between text-slate-400">
          <span>API Status</span>
          <span className="flex items-center gap-1.5 font-medium text-slate-200">
            <span
              className={`h-1.5 w-1.5 rounded-full ${backendOnline === true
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
