import { useEffect, useState } from 'react';
import { AlertCircle, Loader2, Table2 } from 'lucide-react';
import { fetchDocumentTables } from '../services/api';
import type { TableItem } from '../types/document';

interface TableViewerProps {
  documentId: string;
  pageCount: number;
}

export function TableViewer({ documentId, pageCount }: TableViewerProps) {
  const [pageFilter, setPageFilter] = useState<number | ''>('');
  const [tables, setTables] = useState<TableItem[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    setPageFilter('');
  }, [documentId]);

  useEffect(() => {
    let cancelled = false;
    const loadTables = async () => {
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const res = await fetchDocumentTables(
          documentId,
          pageFilter === '' ? undefined : pageFilter,
        );
        if (!cancelled) {
          setTables(res.items);
        }
      } catch (err) {
        if (!cancelled) {
          setTables([]);
          setErrorMessage(
            err instanceof Error ? err.message : 'Failed to load tables.',
          );
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    };

    void loadTables();
    return () => {
      cancelled = true;
    };
  }, [documentId, pageFilter]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 px-4 py-2.5">
        <span className="text-xs font-medium text-slate-700">
          {tables.length} extracted table(s)
          {pageFilter !== '' ? ` on Page ${pageFilter}` : ' across document'}
        </span>

        <div className="flex items-center gap-2">
          <label
            htmlFor="table-page-filter"
            className="text-xs text-slate-600"
          >
            Filter by page:
          </label>
          <select
            id="table-page-filter"
            value={pageFilter}
            disabled={isLoading}
            onChange={(e) =>
              setPageFilter(e.target.value ? Number(e.target.value) : '')
            }
            className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-800"
          >
            <option value="">All Pages</option>
            {Array.from({ length: pageCount }, (_, i) => i + 1).map((num) => (
              <option key={num} value={num}>
                Page {num}
              </option>
            ))}
          </select>
        </div>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span>Loading extracted tables...</span>
        </div>
      ) : errorMessage ? (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
          <span>{errorMessage}</span>
        </div>
      ) : tables.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-md border border-slate-200 bg-slate-50 py-10 text-center">
          <Table2 className="h-8 w-8 text-slate-300" />
          <p className="mt-2 text-sm font-medium text-slate-700">
            No tables detected
          </p>
          <p className="mt-1 text-xs text-slate-500">
            pdfplumber did not detect structured tables
            {pageFilter !== '' ? ` on Page ${pageFilter}` : ' in this document'}.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {tables.map((tbl) => {
            const colIndices = Array.from(
              { length: tbl.column_count },
              (_, i) => i,
            );
            return (
              <div
                key={tbl.id}
                className="overflow-hidden rounded-md border border-slate-200 bg-white"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-100 px-3.5 py-2 text-xs text-slate-700">
                  <span className="font-semibold">
                    Page {tbl.page_number} — Table #{tbl.table_index}
                  </span>
                  <span className="text-slate-600">
                    {tbl.row_count} rows × {tbl.column_count} columns •{' '}
                    {tbl.extraction_method}
                  </span>
                </div>

                <div className="max-h-96 overflow-auto">
                  <table className="min-w-full border-collapse text-left text-xs">
                    <tbody>
                      {tbl.table_data.raw_rows.map((row, rIdx) => (
                        <tr
                          key={rIdx}
                          className={
                            rIdx === 0
                              ? 'bg-slate-50 font-medium text-slate-900'
                              : 'border-t border-slate-200 text-slate-800'
                          }
                        >
                          {colIndices.map((cIdx) => {
                            const cellVal = row[cIdx];
                            return (
                              <td
                                key={cIdx}
                                className="border-r border-slate-200 px-3 py-2 align-top last:border-r-0"
                              >
                                {cellVal !== undefined &&
                                cellVal !== null &&
                                cellVal !== '' ? (
                                  cellVal
                                ) : (
                                  <span className="text-slate-300">—</span>
                                )}
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
