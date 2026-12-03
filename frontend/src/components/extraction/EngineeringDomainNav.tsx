import {
  ENGINEERING_DOMAINS,
  type EngineeringDomain,
} from '../../types/extraction';

interface EngineeringDomainNavProps {
  selectedDomain: 'all' | EngineeringDomain;
  onSelectDomain: (domain: 'all' | EngineeringDomain) => void;
  domainCounts: Record<EngineeringDomain, number> | null;
  totalCount: number | null;
}

export function EngineeringDomainNav({
  selectedDomain,
  onSelectDomain,
  domainCounts,
  totalCount,
}: EngineeringDomainNavProps) {
  return (
    <div
      className="rounded-lg border border-slate-200 bg-white p-2 shadow-xs"
      role="tablist"
      aria-label="Engineering domains"
    >
      <div className="flex flex-wrap gap-1.5">
        <button
          type="button"
          role="tab"
          aria-selected={selectedDomain === 'all'}
          onClick={() => onSelectDomain('all')}
          className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
            selectedDomain === 'all'
              ? 'bg-blue-600 text-white'
              : 'text-slate-700 hover:bg-slate-100'
          }`}
        >
          <span>All Domains</span>
          {totalCount !== null && (
            <span
              className={`rounded px-1.5 py-0.5 font-mono text-[11px] ${
                selectedDomain === 'all'
                  ? 'bg-blue-500 text-white'
                  : 'bg-slate-100 text-slate-600'
              }`}
            >
              {totalCount}
            </span>
          )}
        </button>

        {ENGINEERING_DOMAINS.map((domain) => {
          const isSelected = selectedDomain === domain.id;
          const count = domainCounts ? domainCounts[domain.id] : null;
          return (
            <button
              key={domain.id}
              type="button"
              role="tab"
              aria-selected={isSelected}
              onClick={() => onSelectDomain(domain.id)}
              className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                isSelected
                  ? 'bg-blue-600 text-white'
                  : 'text-slate-700 hover:bg-slate-100'
              }`}
            >
              <span>{domain.label}</span>
              {count !== null && (
                <span
                  className={`rounded px-1.5 py-0.5 font-mono text-[11px] ${
                    isSelected
                      ? 'bg-blue-500 text-white'
                      : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {count}
                </span>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
