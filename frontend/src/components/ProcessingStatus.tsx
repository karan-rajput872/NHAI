import { BookOpen, FileText, Hash } from 'lucide-react';
import type { DocumentProcessResponse } from '../types/document';

interface ProcessingStatusProps {
  documents: DocumentProcessResponse[];
  selectedDocIndex: number;
  onSelectDoc: (index: number) => void;
}

export function ProcessingStatus({
  documents,
  selectedDocIndex,
  onSelectDoc,
}: ProcessingStatusProps) {
  if (documents.length === 0) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
        <h2 className="text-base font-semibold text-slate-900">
          Document Processing Status
        </h2>
        <p className="mt-2 text-sm text-slate-600">
          No DPR documents have been processed in this session yet. Upload a PDF
          to inspect extracted text and page references.
        </p>
      </section>
    );
  }

  const activeDoc = documents[selectedDocIndex] ?? documents[0];

  return (
    <section className="space-y-4 rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Extracted Document Content
          </h2>
          <p className="mt-0.5 text-sm text-slate-600">
            Page-by-page text extracted via PyMuPDF with exact page references.
          </p>
        </div>

        {documents.length > 1 && (
          <select
            aria-label="Select processed document"
            value={selectedDocIndex}
            onChange={(e) => onSelectDoc(Number(e.target.value))}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-800"
          >
            {documents.map((doc, idx) => (
              <option key={`${doc.document_name}-${doc.processed_at}`} value={idx}>
                {doc.document_name} ({doc.page_count} pages)
              </option>
            ))}
          </select>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
            <FileText className="h-4 w-4" />
            <span>Document Name</span>
          </div>
          <p className="mt-1 truncate text-sm font-semibold text-slate-900">
            {activeDoc.document_name}
          </p>
        </div>

        <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
            <BookOpen className="h-4 w-4" />
            <span>Total Pages</span>
          </div>
          <p className="mt-1 text-sm font-semibold text-slate-900">
            {activeDoc.page_count}
          </p>
        </div>

        <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
            <Hash className="h-4 w-4" />
            <span>Extracted Characters</span>
          </div>
          <p className="mt-1 text-sm font-semibold text-slate-900">
            {activeDoc.total_characters.toLocaleString()}
          </p>
        </div>
      </div>

      <div className="max-h-[480px] space-y-3 overflow-y-auto pr-1">
        {activeDoc.pages.map((page) => (
          <div
            key={page.page_number}
            className="rounded-md border border-slate-200 bg-slate-50"
          >
            <div className="flex items-center justify-between border-b border-slate-200 bg-slate-100 px-3.5 py-2 text-xs font-medium text-slate-700">
              <span>
                {activeDoc.document_name} — Page {page.page_number} of{' '}
                {activeDoc.page_count}
              </span>
              <span>{page.char_count.toLocaleString()} chars</span>
            </div>
            <pre className="whitespace-pre-wrap break-words p-3.5 font-mono text-xs leading-relaxed text-slate-800">
              {page.text || '[No extractable text found on this page]'}
            </pre>
          </div>
        ))}
      </div>
    </section>
  );
}
