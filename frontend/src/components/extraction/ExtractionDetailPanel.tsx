import { ExternalLink, FileText, Info, X } from 'lucide-react';
import { Link } from 'react-router-dom';
import { DOCUMENT_STREAM_API_AVAILABLE } from '../../services/documentService';
import type { ManagedDocument } from '../../types/documentManagement';
import {
  ENGINEERING_DOMAIN_MAP,
  type ExtractedParameter,
} from '../../types/extraction';
import { Button } from '../ui/Button';
import { ExtractionStatusBadge } from './ExtractionStatusBadge';

interface ExtractionDetailPanelProps {
  parameter: ExtractedParameter | null;
  projectId: string;
  sessionDocs: ManagedDocument[];
  onClose: () => void;
}

export function ExtractionDetailPanel({
  parameter,
  projectId,
  sessionDocs,
  onClose,
}: ExtractionDetailPanelProps) {
  if (!parameter) return null;

  const domainMeta = ENGINEERING_DOMAIN_MAP[parameter.domain];

  // Match a locally uploaded session PDF if the user processed the same filename.
  const matchingSessionDoc = parameter.source_document_name
    ? sessionDocs.find(
        (doc) =>
          doc.documentName.toLowerCase() ===
          parameter.source_document_name?.toLowerCase(),
      )
    : undefined;

  const matchingPage =
    matchingSessionDoc && parameter.page_number !== null
      ? matchingSessionDoc.pages?.find(
          (p) => p.page_number === parameter.page_number,
        )
      : undefined;

  const evidenceTargetUrl = parameter.source_document_name
    ? `/projects/${encodeURIComponent(projectId)}/evidence/latest?doc=${encodeURIComponent(
        parameter.source_document_name,
      )}${
        parameter.page_number !== null
          ? `&page=${parameter.page_number}`
          : ''
      }`
    : `/projects/${encodeURIComponent(projectId)}/evidence/latest`;

  return (
    <section
      aria-label="Parameter source traceability details"
      className="space-y-4 rounded-lg border border-slate-200 bg-white p-6 shadow-xs"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 pb-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold text-slate-900">
              {parameter.parameter_name}
            </h2>
            <ExtractionStatusBadge status={parameter.extraction_status} />
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Domain: {domainMeta?.label ?? parameter.domain} &middot; ID:{' '}
            <span className="font-mono">{parameter.parameter_id}</span>
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Link to={evidenceTargetUrl}>
            <Button
              variant="primary"
              size="sm"
              leftIcon={<ExternalLink className="h-3.5 w-3.5" />}
            >
              Inspect Source
            </Button>
          </Link>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close parameter details"
            className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Extracted Value & Source Metadata */}
      <dl className="grid gap-4 rounded-md border border-slate-200 bg-slate-50 p-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <dt className="text-slate-500">Extracted Value &amp; Unit</dt>
          <dd className="mt-1 font-mono text-sm font-semibold text-slate-900">
            {parameter.extracted_value !== null &&
            parameter.extracted_value !== ''
              ? `${parameter.extracted_value}${parameter.unit ? ` ${parameter.unit}` : ''}`
              : '—'}
          </dd>
        </div>

        <div>
          <dt className="text-slate-500">Source Document</dt>
          <dd className="mt-1 flex items-center gap-1.5 font-medium text-slate-900">
            <FileText className="h-3.5 w-3.5 shrink-0 text-slate-500" />
            <span className="truncate">
              {parameter.source_document_name || '—'}
            </span>
          </dd>
        </div>

        <div>
          <dt className="text-slate-500">Page &amp; Section Reference</dt>
          <dd className="mt-1 font-medium text-slate-900">
            {parameter.page_number !== null
              ? `Page ${parameter.page_number}`
              : 'Page —'}
            {parameter.section_reference
              ? ` · ${parameter.section_reference}`
              : ''}
          </dd>
        </div>

        <div>
          <dt className="text-slate-500">Extraction Confidence</dt>
          <dd className="mt-1 font-mono font-semibold text-slate-900">
            {typeof parameter.confidence === 'number'
              ? `${Math.round(parameter.confidence * 100)}%`
              : 'Not provided by API'}
          </dd>
        </div>
      </dl>

      {(parameter.table_reference ||
        parameter.row_index != null ||
        parameter.bbox) && (
        <div className="rounded-md border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-700">
          <span className="font-semibold">Structural Coordinates:</span>{' '}
          {parameter.table_reference && (
            <span>Table {parameter.table_reference} </span>
          )}
          {parameter.row_index != null && (
            <span>&middot; Row {parameter.row_index} </span>
          )}
          {parameter.bbox && (
            <span className="font-mono">
              &middot; BBox [{parameter.bbox.join(', ')}]
            </span>
          )}
        </div>
      )}

      {/* Original Extracted Text Snippet */}
      <div className="space-y-1.5">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
          Original Extracted Text Snippet
        </h3>
        {parameter.source_snippet ? (
          <pre className="whitespace-pre-wrap break-words rounded-md border border-slate-200 bg-slate-50 p-3.5 font-mono text-xs leading-relaxed text-slate-800">
            {parameter.source_snippet}
          </pre>
        ) : matchingPage ? (
          <pre className="max-h-48 overflow-y-auto whitespace-pre-wrap break-words rounded-md border border-slate-200 bg-slate-50 p-3.5 font-mono text-xs leading-relaxed text-slate-800">
            {matchingPage.text || '[No extractable text found on this page]'}
          </pre>
        ) : (
          <p className="rounded-md border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-500">
            No source snippet returned for this parameter.
          </p>
        )}
      </div>

      {/* Multi-document / Additional Evidence References */}
      {parameter.evidence && parameter.evidence.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
            Source Evidence Citations ({parameter.evidence.length})
          </h3>
          <div className="divide-y divide-slate-200 rounded-md border border-slate-200">
            {parameter.evidence.map((ev) => (
              <div key={ev.evidence_id} className="p-3 text-xs">
                <p className="font-medium text-slate-900">
                  {ev.document_name || 'Unknown document'}{' '}
                  {ev.page_number !== null ? `— Page ${ev.page_number}` : ''}
                  {ev.section_reference ? ` (${ev.section_reference})` : ''}
                </p>
                {ev.source_snippet && (
                  <p className="mt-1 font-mono text-[11px] text-slate-600">
                    {ev.source_snippet}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {!DOCUMENT_STREAM_API_AVAILABLE && (
        <div className="flex items-start gap-2 rounded-md border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-600">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-600" />
          <p>
            Binary PDF preview requires{' '}
            <code className="font-mono text-slate-800">
              GET /api/v1/documents/&#123;document_id&#125;/file
            </code>{' '}
            on the backend. Clicking <strong>Inspect Source</strong> opens the
            extracted-text evidence view where available.
          </p>
        </div>
      )}
    </section>
  );
}
