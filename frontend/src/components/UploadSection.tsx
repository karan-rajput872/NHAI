import { useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  Loader2,
  UploadCloud,
  X,
} from 'lucide-react';
import type { DocumentProcessResponse } from '../types/document';

const DEFAULT_MAX_UPLOAD_SIZE_MB = 25;

function resolveConfiguredMaxUploadMb(): number {
  const raw = import.meta.env.VITE_MAX_UPLOAD_SIZE_MB;
  const parsed = raw ? Number(raw) : NaN;
  return Number.isFinite(parsed) && parsed > 0
    ? parsed
    : DEFAULT_MAX_UPLOAD_SIZE_MB;
}

interface UploadSectionProps {
  isUploading: boolean;
  errorMessage: string | null;
  lastResult: DocumentProcessResponse | null;
  onUpload: (file: File) => Promise<void>;
  maxUploadSizeMb?: number;
}

export function UploadSection({
  isUploading,
  errorMessage,
  lastResult,
  onUpload,
  maxUploadSizeMb,
}: UploadSectionProps) {
  const effectiveMaxSizeMb =
    typeof maxUploadSizeMb === 'number' &&
    Number.isFinite(maxUploadSizeMb) &&
    maxUploadSizeMb > 0
      ? maxUploadSizeMb
      : resolveConfiguredMaxUploadMb();
  const effectiveMaxSizeBytes = effectiveMaxSizeMb * 1024 * 1024;
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [clientError, setClientError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [hideLastSuccess, setHideLastSuccess] = useState(false);

  const validateAndSelect = (file: File | undefined) => {
    if (isUploading) return;
    setClientError(null);
    if (!file) return;

    setHideLastSuccess(true);

    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setSelectedFile(null);
      setClientError('Invalid file type. Please select a PDF (.pdf) document.');
      return;
    }

    if (file.size === 0) {
      setSelectedFile(null);
      setClientError('Selected PDF file is empty.');
      return;
    }

    if (file.size > effectiveMaxSizeBytes) {
      setSelectedFile(null);
      setClientError(
        `File size exceeds the ${effectiveMaxSizeMb} MB upload limit.`,
      );
      return;
    }

    setSelectedFile(file);
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    validateAndSelect(event.target.files?.[0]);
    event.target.value = '';
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (isUploading) return;
    validateAndSelect(event.dataTransfer.files?.[0]);
  };

  const handleClearSelection = () => {
    if (isUploading) return;
    setSelectedFile(null);
    setClientError(null);
    if (inputRef.current) {
      inputRef.current.value = '';
    }
  };

  const handleSubmit = async () => {
    if (!selectedFile || isUploading) return;
    setHideLastSuccess(false);
    await onUpload(selectedFile);
  };

  const displayError = clientError || errorMessage;

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
      <div className="mb-4">
        <h2 className="text-base font-semibold text-slate-900">
          Upload DPR Document (PDF)
        </h2>
        <p className="mt-1 text-sm text-slate-600">
          Select a highway Detailed Project Report PDF to extract page-level
          text and page references via the live backend service. Maximum size:{' '}
          {effectiveMaxSizeMb} MB.
        </p>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!isUploading) {
            setIsDragging(true);
          }
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        aria-disabled={isUploading}
        className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-8 text-center transition-colors ${
          isUploading
            ? 'cursor-not-allowed border-slate-200 bg-slate-50 opacity-70'
            : isDragging
              ? 'border-blue-500 bg-blue-50'
              : 'border-slate-300 bg-slate-50 hover:border-slate-400'
        }`}
      >
        <UploadCloud className="h-9 w-9 text-slate-400" />
        <p className="mt-3 text-sm font-medium text-slate-700">
          Drag and drop a PDF file here, or browse from your computer
        </p>
        <p className="mt-1 text-xs text-slate-500">
          Accepted format: .pdf only
        </p>

        <input
          ref={inputRef}
          type="file"
          accept=".pdf,application/pdf"
          onChange={handleFileChange}
          disabled={isUploading}
          className="hidden"
          aria-label="Select DPR PDF file"
        />

        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          disabled={isUploading}
          className="mt-4 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-2xs hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Choose PDF File
        </button>
      </div>

      {selectedFile && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 px-4 py-3">
          <div className="flex min-w-0 items-center gap-3">
            <FileText className="h-5 w-5 shrink-0 text-blue-600" />
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-slate-900">
                {selectedFile.name}
              </p>
              <p className="text-xs text-slate-500">
                {(selectedFile.size / 1024).toFixed(1)} KB
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleClearSelection}
              disabled={isUploading}
              aria-label="Clear selected PDF"
              className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <X className="h-3.5 w-3.5" />
              Clear
            </button>

            <button
              type="button"
              onClick={handleSubmit}
              disabled={isUploading}
              className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isUploading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Processing PDF...
                </>
              ) : (
                'Process Document'
              )}
            </button>
          </div>
        </div>
      )}

      {displayError && (
        <div
          role="alert"
          className="mt-4 flex items-start gap-2.5 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
          <span>{displayError}</span>
        </div>
      )}

      {!displayError && !isUploading && !hideLastSuccess && lastResult && (
        <div className="mt-4 flex items-start gap-2.5 rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
          <span>
            Successfully extracted {lastResult.page_count} page(s) from{' '}
            <strong>{lastResult.document_name}</strong>.
          </span>
        </div>
      )}
    </section>
  );
}
