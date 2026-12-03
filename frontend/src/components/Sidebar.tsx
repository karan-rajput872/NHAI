import {
  FileCheck2,
  FileSearch,
  FileUp,
  FolderOpen,
  LayoutDashboard,
  ShieldCheck,
} from 'lucide-react';
import type { NavSection } from '../types/document';

interface SidebarProps {
  activeSection: NavSection;
  onSelect: (section: NavSection) => void;
  backendOnline: boolean | null;
  hasSelectedDocument: boolean;
}

const NAV_ITEMS: {
  id: NavSection;
  label: string;
  icon: typeof LayoutDashboard;
}[] = [
    { id: 'overview', label: 'Dashboard Overview', icon: LayoutDashboard },
    { id: 'upload', label: 'Upload DPR Documents', icon: FileUp },
    { id: 'library', label: 'Document Library', icon: FolderOpen },
    { id: 'detail', label: 'Document Inspector', icon: FileSearch },
    { id: 'validation', label: 'Validation Results', icon: FileCheck2 },
  ];

export function Sidebar({
  activeSection,
  onSelect,
  backendOnline,
  hasSelectedDocument,
}: SidebarProps) {
  return (
    <aside className="flex w-64 shrink-0 flex-col border-r border-slate-200 bg-slate-900 text-slate-100">
      <div className="border-b border-slate-800 px-5 py-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-md bg-blue-600 text-white">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-wide text-white">
              DPR Intelligence
            </h1>
            <p className="text-xs text-slate-400">NHAI Engineering Review</p>
          </div>
        </div>
      </div>

      <nav className="flex-1 space-y-1 px-3 py-4" aria-label="Primary">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = activeSection === item.id;
          const isDisabled = item.id === 'detail' && !hasSelectedDocument;
          return (
            <button
              key={item.id}
              type="button"
              disabled={isDisabled}
              onClick={() => onSelect(item.id)}
              className={`flex w-full items-center gap-3 rounded-md px-3 py-2.5 text-left text-sm font-medium transition-colors ${isActive
                  ? 'bg-blue-600 text-white'
                  : isDisabled
                    ? 'cursor-not-allowed text-slate-500'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="border-t border-slate-800 px-4 py-3.5 text-xs">
        <div className="flex items-center justify-between text-slate-400">
          <span>API Service</span>
          <span className="flex items-center gap-1.5 font-medium text-slate-200">
            <span
              className={`h-2 w-2 rounded-full ${backendOnline === true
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
    </aside>
  );
}
