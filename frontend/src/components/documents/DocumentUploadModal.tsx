import { useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  Info,
  Loader2,
  LogIn,
  RotateCcw,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';
import {
  useDprSession,
  type BatchUploadRequestItem,
} from '../../context/DprSessionContext';
import {
  formatFileSize,
  getConfiguredMaxUploadSizeMb,
  PROJECT_DOCUMENTS_API_AVAILABLE,
} from '../../services/documentService';
import {
  DOCUMENT_CATEGORIES,
  type DocumentLifecycleStatus,
  type QueuedUploadFile,
} from '../../types/documentManagement';
import type { DprVolumeType } from '../../types/dpr';
import { Button } from '../ui/Button';
import { DocumentStatusBadge } from './DocumentStatusBadge';

interface DocumentUploadModalProps {
  open: boolean;
  projectId: string;
  isUploading: boolean;
  maxUploadSizeMb?: number;
  onClose: () => void;
  onStartUpload: (
    items: BatchUploadRequestItem[],
    projectId: string,
    onItemUpdate: (
      localId: string,
      patch: {
        status: DocumentLifecycleStatus;
        uploadProgressPct: number;
        errorMessage: string | null;
      },
    ) => void,
  ) => Promise<void>;
}

export function DocumentUploadModal({
  open,
  projectId,
  isUploading,
  maxUploadSizeMb,
  onClose,
  onStartUpload,
}: DocumentUploadModalProps) {
  const location = useLocation();
  const {
    isAuthenticated,
    isAuthLoading,
    authError,
    currentUser,
    startGuestSession,
  } = useDprSession();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [queue, setQueue] = useState<QueuedUploadFile[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [intakeNotice, setIntakeNotice] = useState<string | null>(null);
  const [hasRunBatch, setHasRunBatch] = useState(false);

  if (!open) return null;

  const canUploadWithRole =
    !currentUser ||
    currentUser.role === 'ENGINEER' ||
    currentUser.role === 'ADMIN';
  const uploadAuthBlocked = !isAuthenticated || isAuthLoading || !canUploadWithRole;

  const effectiveMaxMb =
    typeof maxUploadSizeMb === 'number' && maxUploadSizeMb > 0
      ? maxUploadSizeMb
      : getConfiguredMaxUploadSizeMb();
  const effectiveMaxBytes = effectiveMaxMb * 1024 * 1024;

  const validateFile = (file: File): string | null => {
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      return 'Only PDF files (.pdf) are supported.';
    }
    if (file.size === 0) {
      return 'File is empty (0 bytes).';
    }
    if (file.size > effectiveMaxBytes) {
      return `Exceeds ${effectiveMaxMb} MB upload limit.`;
    }
    return null;
  };

  const addFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0 || isUploading) return;
    setHasRunBatch(false);

    const incoming = Array.from(fileList);
    // Only consider active or completed items as duplicates; failed items may be re-selected cleanly.
    const activeKeys = new Set(
      queue
        .filter((q) => q.status !== 'failed')
        .map((q) => `${q.file.name}::${q.file.size}`),
    );

    const additions: QueuedUploadFile[] = [];
    const replacedKeys = new Set<string>();
    let skippedDuplicates = 0;

    for (const file of incoming) {
      const key = `${file.name}::${file.size}`;
      if (activeKeys.has(key)) {
        skippedDuplicates += 1;
        continue;
      }
      activeKeys.add(key);
      replacedKeys.add(key);

      const validationError = validateFile(file);
      additions.push({
        localId: `intake-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        file,
        category: 'main_report',
        validationError,
        status: validationError ? 'failed' : 'queued',
        uploadProgressPct: 0,
        errorMessage: validationError,
      });
    }

    setIntakeNotice(
      skippedDuplicates > 0
        ? `Skipped ${skippedDuplicates} duplicate file(s) already queued or completed.`
        : null,
    );

    if (additions.length > 0) {
      setQueue((prev) => [
        ...prev.filter(
          (q) =>
            !(
              q.status === 'failed' &&
              replacedKeys.has(`${q.file.name}::${q.file.size}`)
            ),
        ),
        ...additions,
      ]);
    }
  };

  const handleFileInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    addFiles(event.target.files);
    event.target.value = '';
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (isUploading) return;
    addFiles(event.dataTransfer.files);
  };

  const handleCategoryChange = (localId: string, category: DprVolumeType) => {
    if (isUploading) return;
    setQueue((prev) =>
      prev.map((item) =>
        item.localId === localId ? { ...item, category } : item,
      ),
    );
  };

  const handleRemoveItem = (localId: string) => {
    if (isUploading) return;
    setQueue((prev) => prev.filter((item) => item.localId !== localId));
  };

  const handleClearQueue = () => {
    if (isUploading) return;
    setQueue([]);
    setIntakeNotice(null);
    setHasRunBatch(false);
    if (inputRef.current) {
      inputRef.current.value = '';
    }
  };

  const runUploadForItems = async (itemsToUpload: QueuedUploadFile[]) => {
    if (isUploading || itemsToUpload.length === 0) return;
    setHasRunBatch(true);
    setIntakeNotice(null);

    await onStartUpload(
      itemsToUpload.map((item) => ({
        localId: item.localId,
        file: item.file,
        category: item.category,
      })),
      projectId,
      (localId, patch) => {
        setQueue((prev) =>
          prev.map((row) =>
            row.localId === localId
              ? {
                  ...row,
                  status: patch.status,
                  uploadProgressPct: patch.uploadProgressPct,
                  errorMessage: patch.errorMessage,
                }
              : row,
          ),
        );
      },
    );
  };

  const validQueuedItems = queue.filter(
    (item) => !item.validationError && item.status === 'queued',
  );

  const retryableFailedItems = queue.filter(
    (item) => !item.validationError && item.status === 'failed',
  );

  const handleRetrySingle = async (item: QueuedUploadFile) => {
    if (isUploading || item.validationError) return;
    setQueue((prev) =>
      prev.map((row) =>
        row.localId === item.localId
          ? {
              ...row,
              status: 'queued',
              uploadProgressPct: 0,
              errorMessage: null,
            }
          : row,
      ),
    );
    await runUploadForItems([item]);
  };

  const handleRetryAllFailed = async () => {
    if (isUploading || retryableFailedItems.length === 0) return;
    const retryIds = new Set(retryableFailedItems.map((i) => i.localId));
    setQueue((prev) =>
      prev.map((row) =>
        retryIds.has(row.localId)
          ? {
              ...row,
              status: 'queued',
              uploadProgressPct: 0,
              errorMessage: null,
            }
          : row,
      ),
    );
    await runUploadForItems(retryableFailedItems);
  };

  const handleClose = () => {
    if (isUploading) return;
    onClose();
  };

  const batchHadFailures = queue.some((item) => item.status === 'failed');
  const batchHasCompleted = queue.some((item) => item.status === 'completed');

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="upload-modal-title"
    >
      <div className="flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-lg border border-slate-200 bg-white shadow-lg">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div>
            <h2
              id="upload-modal-title"
              className="text-base font-semibold text-slate-900"
            >
              Upload DPR Documents
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Target:{' '}
              <span className="font-medium text-slate-700">
                {projectId === 'default'
                  ? 'Temporary session'
                  : `Project ${projectId}`}
              </span>{' '}
              &middot; Max {effectiveMaxMb} MB per PDF
            </p>
          </div>
          <button
            type="button"
            onClick={handleClose}
            disabled={isUploading}
            aria-label="Close upload dialog"
            className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-6">
          {!isAuthenticated && (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-950"
            >
              <div className="flex items-start gap-2">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                <div>
                  <p className="font-semibold">Authentication required</p>
                  <p className="mt-0.5 text-amber-900">
                    {isAuthLoading
                      ? 'Initializing authenticated session...'
                      : authError ||
                        'Sign in with your NHAI engineering account (or start an isolated guest workspace) before uploading or retrying DPR PDFs.'}
                  </p>
                </div>
              </div>
              {!isAuthLoading && (
                <div className="flex items-center gap-2">
                  <Link
                    to="/login"
                    state={{ from: location.pathname }}
                    onClick={handleClose}
                    className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                  >
                    <LogIn className="h-3.5 w-3.5" />
                    Sign in
                  </Link>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => void startGuestSession()}
                  >
                    Guest Workspace
                  </Button>
                </div>
              )}
            </div>
          )}

          {isAuthenticated && currentUser && !canUploadWithRole && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
              <div>
                <p className="font-semibold">Upload restricted for role {currentUser.role}</p>
                <p className="mt-0.5">
                  Document uploads require an ENGINEER or ADMIN account. Sign out and sign in with an authorized engineering account.
                </p>
              </div>
            </div>
          )}

          <div className="flex items-start gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-blue-600" />
            <p>
              {PROJECT_DOCUMENTS_API_AVAILABLE && projectId !== 'default'
                ? `Uploading to Project ${projectId}.`
                : 'Files are processed via the live PDF extraction endpoint and held in temporary session memory.'}
            </p>
          </div>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              if (!isUploading) setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
            aria-disabled={isUploading}
            className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-6 text-center transition-colors ${
              isUploading
                ? 'cursor-not-allowed border-slate-200 bg-slate-50 opacity-65'
                : isDragging
                  ? 'border-blue-500 bg-blue-50'
                  : 'border-slate-300 bg-slate-50 hover:border-slate-400'
            }`}
          >
            <UploadCloud className="h-8 w-8 text-slate-400" />
            <p className="mt-2.5 text-sm font-medium text-slate-700">
              Drag and drop multiple DPR PDFs here, or browse files
            </p>
            <p className="mt-0.5 text-xs text-slate-500">
              Accepted format: .pdf &middot; Assign a DPR volume category to each
              file below
            </p>
            <input
              ref={inputRef}
              type="file"
              multiple
              accept=".pdf,application/pdf"
              onChange={handleFileInputChange}
              disabled={isUploading}
              className="hidden"
              aria-label="Select multiple DPR PDF files"
            />
            <Button
              variant="secondary"
              size="sm"
              className="mt-3"
              disabled={isUploading}
              onClick={() => inputRef.current?.click()}
            >
              Select PDF Files
            </Button>
          </div>

          {intakeNotice && (
            <div className="flex items-center gap-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
              <AlertCircle className="h-4 w-4 shrink-0 text-amber-600" />
              <span>{intakeNotice}</span>
            </div>
          )}

          {queue.length > 0 && (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Intake Queue ({queue.length} file
                  {queue.length === 1 ? '' : 's'})
                </h3>
                <button
                  type="button"
                  onClick={handleClearQueue}
                  disabled={isUploading}
                  className="text-xs font-medium text-slate-500 hover:text-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Clear queue
                </button>
              </div>

              <div className="divide-y divide-slate-200 rounded-lg border border-slate-200">
                {queue.map((item) => (
                  <div
                    key={item.localId}
                    className="flex flex-col gap-3 p-3 md:flex-row md:items-center md:justify-between"
                  >
                    <div className="flex min-w-0 flex-1 items-start gap-2.5">
                      <FileText className="mt-0.5 h-4 w-4 shrink-0 text-blue-600" />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium text-slate-900">
                          {item.file.name}
                        </p>
                        <p className="text-xs text-slate-500">
                          {formatFileSize(item.file.size)}
                        </p>

                        {item.status === 'uploading' && (
                          <div className="mt-1.5 max-w-xs">
                            <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                              <div
                                className="h-full bg-blue-600 transition-all"
                                style={{ width: `${item.uploadProgressPct}%` }}
                              />
                            </div>
                          </div>
                        )}

                        {item.status === 'processing' && (
                          <p className="mt-1 flex items-center gap-1 text-xs text-blue-700">
                            <Loader2 className="h-3 w-3 animate-spin" />
                            Upload complete (100%). Extracting text on backend...
                          </p>
                        )}

                        {item.errorMessage && (
                          <p className="mt-1 flex items-start gap-1 text-xs text-rose-700">
                            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                            <span>{item.errorMessage}</span>
                          </p>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <select
                        aria-label={`Category for ${item.file.name}`}
                        value={item.category}
                        disabled={
                          isUploading ||
                          (item.status !== 'queued' &&
                            !(item.status === 'failed' && !item.validationError))
                        }
                        onChange={(e) =>
                          handleCategoryChange(
                            item.localId,
                            e.target.value as DprVolumeType,
                          )
                        }
                        className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 disabled:bg-slate-100 disabled:text-slate-500"
                      >
                        {DOCUMENT_CATEGORIES.map((cat) => (
                          <option key={cat.id} value={cat.id}>
                            {cat.label}
                          </option>
                        ))}
                      </select>

                      <DocumentStatusBadge
                        status={item.status}
                        uploadProgressPct={item.uploadProgressPct}
                      />

                      {item.status === 'failed' && !item.validationError && (
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={isUploading || uploadAuthBlocked}
                          onClick={() => void handleRetrySingle(item)}
                          leftIcon={<RotateCcw className="h-3 w-3" />}
                        >
                          Retry
                        </Button>
                      )}

                      <button
                        type="button"
                        onClick={() => handleRemoveItem(item.localId)}
                        disabled={isUploading}
                        aria-label={`Remove ${item.file.name}`}
                        className="rounded p-1.5 text-slate-400 hover:bg-slate-100 hover:text-rose-600 disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {hasRunBatch && !isUploading && (
            <div
              className={`flex items-center gap-2 rounded-md border px-3.5 py-2.5 text-xs ${
                batchHadFailures && !batchHasCompleted
                  ? 'border-rose-200 bg-rose-50 text-rose-900'
                  : batchHadFailures
                    ? 'border-amber-200 bg-amber-50 text-amber-900'
                    : 'border-emerald-200 bg-emerald-50 text-emerald-900'
              }`}
            >
              {batchHadFailures ? (
                <AlertCircle className="h-4 w-4 shrink-0" />
              ) : (
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
              )}
              <span>
                {batchHadFailures
                  ? 'Upload batch finished with failure(s). You can retry failed uploads, re-select corrected files, or close to inspect completed items.'
                  : 'Batch upload finished. Inspect completed documents in the document list or add more PDFs.'}
              </span>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-slate-50 px-6 py-3.5">
          <span className="text-xs text-slate-500">
            {validQueuedItems.length} valid file(s) ready
            {retryableFailedItems.length > 0
              ? ` · ${retryableFailedItems.length} failed`
              : ''}
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={isUploading}
              onClick={handleClose}
            >
              {hasRunBatch && !isUploading ? 'Done' : 'Cancel'}
            </Button>

            {retryableFailedItems.length > 0 && (
              <Button
                variant="secondary"
                size="sm"
                disabled={isUploading || uploadAuthBlocked}
                onClick={() => void handleRetryAllFailed()}
                leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
              >
                Retry Failed ({retryableFailedItems.length})
              </Button>
            )}

            <Button
              variant="primary"
              size="sm"
              loading={isUploading}
              disabled={isUploading || uploadAuthBlocked || validQueuedItems.length === 0}
              onClick={() => void runUploadForItems(validQueuedItems)}
            >
              {isUploading
                ? 'Uploading & Processing...'
                : `Upload${validQueuedItems.length > 0 ? ` (${validQueuedItems.length})` : ''}`}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
