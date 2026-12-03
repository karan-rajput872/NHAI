import {
  ENGINEERING_DOMAINS,
  ENGINEERING_DOMAIN_MAP,
  type EngineeringDomain,
} from '../../types/extraction';

interface ExtractionSupportedSchemaPanelProps {
  selectedDomain: 'all' | EngineeringDomain;
  searchQuery: string;
}

export function ExtractionSupportedSchemaPanel({
  selectedDomain,
  searchQuery,
}: ExtractionSupportedSchemaPanelProps) {
  const domains =
    selectedDomain === 'all'
      ? ENGINEERING_DOMAINS
      : [ENGINEERING_DOMAIN_MAP[selectedDomain]];

  const term = searchQuery.trim().toLowerCase();

  return (
    <section className="rounded-lg border border-slate-200 bg-white shadow-xs">
      <div className="border-b border-slate-200 px-5 py-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Supported Engineering Parameter Schema
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              UI-supported parameter definitions awaiting structured extraction
              output from the backend. No values are fabricated.
            </p>
          </div>
          <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
            Schema Reference Only
          </span>
        </div>
      </div>

      <div className="divide-y divide-slate-200">
        {domains.map((domain) => {
          const matchingParams = domain.supportedParameters.filter(
            (param) => !term || param.toLowerCase().includes(term),
          );
          if (term && matchingParams.length === 0) return null;

          return (
            <div key={domain.id} className="p-4 sm:px-5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  {domain.label}
                </h3>
                <span className="text-xs text-slate-500">
                  {domain.description}
                </span>
              </div>
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {matchingParams.map((paramName) => (
                  <span
                    key={paramName}
                    className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-700"
                  >
                    {paramName}
                  </span>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
