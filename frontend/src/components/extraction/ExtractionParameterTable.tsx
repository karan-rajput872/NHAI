import { useEffect, useState, type ReactNode } from 'react';
import { ChevronLeft, ChevronRight, Eye } from 'lucide-react';
import {
  ENGINEERING_DOMAIN_MAP,
  type ExtractedParameter,
} from '../../types/extraction';
import { Button } from '../ui/Button';
import { DataTable, type DataTableColumn } from '../ui/DataTable';
import { ExtractionStatusBadge } from './ExtractionStatusBadge';

const ROWS_PER_PAGE = 25;

interface ExtractionParameterTableProps {
  parameters: ExtractedParameter[];
  selectedParameterId: string | null;
  onSelectParameter: (param: ExtractedParameter) => void;
  emptyState: ReactNode;
}

export function ExtractionParameterTable({
  parameters,
  selectedParameterId,
  onSelectParameter,
  emptyState,
}: ExtractionParameterTableProps) {
  const [pageIndex, setPageIndex] = useState(0);

  useEffect(() => {
    setPageIndex(0);
  }, [parameters.length]);

  const totalPages = Math.max(1, Math.ceil(parameters.length / ROWS_PER_PAGE));
  const safePageIndex = Math.min(pageIndex, totalPages - 1);
  const visibleRows = parameters.slice(
    safePageIndex * ROWS_PER_PAGE,
    (safePageIndex + 1) * ROWS_PER_PAGE,
  );

  const columns: DataTableColumn<ExtractedParameter>[] = [
    {
      key: 'parameter',
      header: 'Parameter',
      render: (row) => (
        <div className="min-w-0">
          <p className="font-medium text-slate-900">{row.parameter_name}</p>
          <p className="text-[11px] text-slate-500">
            {ENGINEERING_DOMAIN_MAP[row.domain]?.label ?? row.domain}
          </p>
        </div>
      ),
    },
    {
      key: 'value',
      header: 'Extracted Value',
      render: (row) => (
        <span className="font-mono text-xs font-semibold text-slate-900">
          {row.extracted_value !== null && row.extracted_value !== ''
            ? String(row.extracted_value)
            : '—'}
        </span>
      ),
    },
    {
      key: 'unit',
      header: 'Unit',
      render: (row) => (
        <span className="text-xs text-slate-600">{row.unit || '—'}</span>
      ),
    },
    {
      key: 'document',
      header: 'Source Document',
      render: (row) => (
        <span className="text-xs text-slate-700">
          {row.source_document_name || '—'}
        </span>
      ),
    },
    {
      key: 'page',
      header: 'Page',
      render: (row) => (
        <span className="font-mono text-xs text-slate-700">
          {row.page_number !== null ? `p. ${row.page_number}` : '—'}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Extraction Status',
      render: (row) => <ExtractionStatusBadge status={row.extraction_status} />,
    },
    {
      key: 'action',
      header: 'Action',
      align: 'right',
      render: (row) => (
        <Button
          variant={selectedParameterId === row.parameter_id ? 'primary' : 'secondary'}
          size="sm"
          leftIcon={<Eye className="h-3.5 w-3.5" />}
          onClick={() => onSelectParameter(row)}
        >
          Inspect Source
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-3">
      <DataTable
        columns={columns}
        data={visibleRows}
        keyExtractor={(row) => row.parameter_id}
        emptyState={emptyState}
      />

      {parameters.length > ROWS_PER_PAGE && (
        <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600 shadow-xs">
          <span>
            Showing {safePageIndex * ROWS_PER_PAGE + 1}&ndash;
            {Math.min(parameters.length, (safePageIndex + 1) * ROWS_PER_PAGE)} of{' '}
            {parameters.length} parameters
          </span>
          <div className="flex items-center gap-1.5">
            <Button
              variant="secondary"
              size="sm"
              disabled={safePageIndex === 0}
              onClick={() => setPageIndex((p) => Math.max(0, p - 1))}
              leftIcon={<ChevronLeft className="h-3.5 w-3.5" />}
            >
              Prev
            </Button>
            <span className="px-2 font-mono">
              {safePageIndex + 1} / {totalPages}
            </span>
            <Button
              variant="secondary"
              size="sm"
              disabled={safePageIndex >= totalPages - 1}
              onClick={() =>
                setPageIndex((p) => Math.min(totalPages - 1, p + 1))
              }
              leftIcon={<ChevronRight className="h-3.5 w-3.5" />}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
