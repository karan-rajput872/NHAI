import { CheckCircle2, Circle, Loader2, XCircle } from 'lucide-react';
import {
  PROCESSING_STAGE_LABELS,
  type ManagedDocument,
} from '../../types/documentManagement';

interface ProcessingStatusPanelProps {
  document: ManagedDocument;
}

export function ProcessingStatusPanel({
  document,
}: ProcessingStatusPanelProps) {
  const isSyncEndpoint = document.source === 'session_sync_api';

  // Sync endpoint (`POST /api/v1/documents/process`) only executes intake, inspection, and text extraction.
  const stagesForSync = PROCESSING_STAGE_LABELS.filter((stage) =>
    [
      'upload_received',
      'pdf_inspection',
      'text_extraction',
      document.status === 'failed'
        ? 'processing_failed'
        : 'processing_completed',
    ].includes(stage.id),
  );

  const stagesToRender = isSyncEndpoint ? stagesForSync : PROCESSING_STAGE_LABELS;

  const getStageState = (
    stageId: string,
  ): 'done' | 'active' | 'error' | 'pending' => {
    if (document.status === 'failed') {
      if (stageId === 'processing_failed') return 'error';
      if (stageId === 'upload_received') return 'done';
      return 'pending';
    }
    if (document.status === 'completed') {
      return stageId === 'processing_failed' ? 'pending' : 'done';
    }
    if (document.status === 'uploading') {
      return stageId === 'upload_received' ? 'active' : 'pending';
    }
    if (document.status === 'processing' || document.status === 'uploaded') {
      if (stageId === 'upload_received' || stageId === 'pdf_inspection') {
        return 'done';
      }
      if (stageId === 'text_extraction') return 'active';
      return 'pending';
    }
    return 'pending';
  };

  return (
    <div className="rounded-md border border-slate-200 bg-slate-50 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
          Processing Pipeline Status
        </h3>
        <span className="font-mono text-[11px] text-slate-500">
          {isSyncEndpoint
            ? 'POST /api/v1/documents/process'
            : 'GET /api/v1/jobs/{job_id}'}
        </span>
      </div>

      {document.processingMessage && (
        <p className="mt-1.5 text-xs text-slate-600">
          {document.processingMessage}
        </p>
      )}

      {document.status === 'uploading' &&
        typeof document.uploadProgressPct === 'number' && (
          <div className="mt-3">
            <div className="flex items-center justify-between text-xs text-slate-600">
              <span>Upload transfer progress (bytes sent)</span>
              <span className="font-mono font-medium">
                {document.uploadProgressPct}%
              </span>
            </div>
            <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full bg-blue-600 transition-all"
                style={{ width: `${document.uploadProgressPct}%` }}
              />
            </div>
          </div>
        )}

      <ol className="mt-3 grid gap-2 sm:grid-cols-2">
        {stagesToRender.map((stage) => {
          const state = getStageState(stage.id);
          return (
            <li
              key={stage.id}
              className={`flex items-center gap-2 rounded border px-2.5 py-2 text-xs ${
                state === 'done'
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                  : state === 'active'
                    ? 'border-blue-200 bg-blue-50 text-blue-900'
                    : state === 'error'
                      ? 'border-rose-200 bg-rose-50 text-rose-900'
                      : 'border-slate-200 bg-white text-slate-500'
              }`}
            >
              {state === 'done' && (
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
              )}
              {state === 'active' && (
                <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-blue-600" />
              )}
              {state === 'error' && (
                <XCircle className="h-3.5 w-3.5 shrink-0 text-rose-600" />
              )}
              {state === 'pending' && (
                <Circle className="h-3.5 w-3.5 shrink-0 text-slate-300" />
              )}
              <span className="font-medium">{stage.label}</span>
            </li>
          );
        })}
      </ol>

      {isSyncEndpoint && (
        <p className="mt-3 text-[11px] text-slate-500">
          OCR processing, table extraction, and structured entity extraction
          stages are not yet active on the backend.
        </p>
      )}
    </div>
  );
}
