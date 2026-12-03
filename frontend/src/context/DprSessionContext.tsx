import {
  createContext,
  useCallback,
  useContext,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchHealth, processDocument } from '../services/api';
import { processDocumentWithProgress } from '../services/documentService';
import type {
  DocumentProcessResponse,
  HealthStatus,
} from '../types/document';
import type {
  DocumentLifecycleStatus,
  ManagedDocument,
} from '../types/documentManagement';
import type { DprVolumeType } from '../types/dpr';

export interface SessionNotification {
  id: string;
  tone: 'info' | 'success' | 'warning' | 'error';
  title: string;
  message: string;
}

export interface BatchUploadRequestItem {
  localId: string;
  file: File;
  category: DprVolumeType;
}

interface DprSessionContextValue {
  health: HealthStatus | null;
  backendOnline: boolean | null;
  healthError: string | null;
  isCheckingHealth: boolean;
  recheckHealth: () => Promise<void>;
  activeProjectId: string;
  setActiveProjectId: (projectId: string) => void;
  processedDocs: DocumentProcessResponse[];
  managedDocs: ManagedDocument[];
  selectedDocIndex: number;
  setSelectedDocIndex: (index: number) => void;
  selectedManagedDocId: string | null;
  setSelectedManagedDocId: (docId: string | null) => void;
  isUploading: boolean;
  uploadError: string | null;
  uploadPdf: (file: File) => Promise<void>;
  uploadDocumentsBatch: (
    items: BatchUploadRequestItem[],
    projectId: string,
    onItemUpdate?: (
      localId: string,
      patch: {
        status: DocumentLifecycleStatus;
        uploadProgressPct: number;
        errorMessage: string | null;
      },
    ) => void,
  ) => Promise<void>;
  removeManagedDoc: (docId: string) => void;
  notifications: SessionNotification[];
  dismissNotification: (id: string) => void;
}

const DprSessionContext = createContext<DprSessionContextValue | null>(null);

export function DprSessionProvider({ children }: { children: ReactNode }) {
  const [activeProjectId, setActiveProjectId] = useState('default');
  const [processedDocs, setProcessedDocs] = useState<DocumentProcessResponse[]>(
    [],
  );
  const [managedDocs, setManagedDocs] = useState<ManagedDocument[]>([]);
  const [selectedDocIndex, setSelectedDocIndex] = useState(0);
  const [selectedManagedDocId, setSelectedManagedDocId] = useState<
    string | null
  >(null);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [notifications, setNotifications] = useState<SessionNotification[]>([]);
  const uploadLockRef = useRef(false);

  const healthQuery = useQuery({
    queryKey: ['backend-health'],
    queryFn: ({ signal }) => fetchHealth(signal),
    retry: 1,
    refetchOnWindowFocus: false,
  });

  const backendOnline = healthQuery.isLoading
    ? null
    : healthQuery.isSuccess
      ? true
      : false;

  const healthError = healthQuery.isError
    ? healthQuery.error instanceof Error
      ? healthQuery.error.message
      : 'Unable to reach backend API.'
    : null;

  const recheckHealth = useCallback(async () => {
    await healthQuery.refetch();
  }, [healthQuery]);

  const dismissNotification = useCallback((id: string) => {
    setNotifications((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const uploadPdf = useCallback(async (file: File) => {
    if (uploadLockRef.current) return;
    uploadLockRef.current = true;
    setIsUploading(true);
    setUploadError(null);
    try {
      const result = await processDocument(file);
      const docId = `session-${Date.now()}-${result.document_name}`;
      setProcessedDocs((prev) => [result, ...prev]);
      setSelectedDocIndex(0);
      setManagedDocs((prev) => [
        {
          id: docId,
          projectId: activeProjectId,
          documentName: result.document_name,
          category: 'main_report',
          fileType: 'PDF',
          fileSizeBytes: result.file_size_bytes,
          pageCount: result.page_count,
          totalCharacters: result.total_characters,
          uploadedAt: result.processed_at,
          processedAt: result.processed_at,
          status: 'completed',
          uploadProgressPct: 100,
          processingStage: 'processing_completed',
          processingMessage: 'Text extraction completed via PyMuPDF.',
          errorMessage: null,
          source: 'session_sync_api',
          pages: result.pages,
        },
        ...prev,
      ]);
      setSelectedManagedDocId(docId);
      setNotifications((prev) => [
        {
          id: `${Date.now()}-${result.document_name}`,
          tone: 'success',
          title: 'PDF Text Extraction Complete',
          message: `Extracted ${result.page_count} page(s) (${result.total_characters.toLocaleString()} chars) from ${result.document_name}.`,
        },
        ...prev.slice(0, 2),
      ]);
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : 'An unexpected error occurred while processing the PDF.';
      setUploadError(message);
    } finally {
      uploadLockRef.current = false;
      setIsUploading(false);
    }
  }, [activeProjectId]);

  const uploadDocumentsBatch = useCallback(
    async (
      items: BatchUploadRequestItem[],
      projectId: string,
      onItemUpdate?: (
        localId: string,
        patch: {
          status: DocumentLifecycleStatus;
          uploadProgressPct: number;
          errorMessage: string | null;
        },
      ) => void,
    ) => {
      if (uploadLockRef.current || items.length === 0) return;
      uploadLockRef.current = true;
      setIsUploading(true);
      setUploadError(null);

      const nowIso = new Date().toISOString();
      const initialRecords: ManagedDocument[] = items.map((item) => ({
        id: item.localId,
        projectId,
        documentName: item.file.name,
        category: item.category,
        fileType: 'PDF',
        fileSizeBytes: item.file.size,
        pageCount: null,
        totalCharacters: null,
        uploadedAt: nowIso,
        processedAt: null,
        status: 'queued',
        uploadProgressPct: 0,
        processingStage: null,
        processingMessage: 'Queued for upload',
        errorMessage: null,
        source: 'session_sync_api',
      }));

      setManagedDocs((prev) => [...initialRecords, ...prev]);

      let succeeded = 0;
      let failed = 0;

      for (const item of items) {
        let lastProgressPct = 0;
        onItemUpdate?.(item.localId, {
          status: 'uploading',
          uploadProgressPct: 0,
          errorMessage: null,
        });
        setManagedDocs((prev) =>
          prev.map((doc) =>
            doc.id === item.localId
              ? {
                  ...doc,
                  status: 'uploading',
                  uploadProgressPct: 0,
                  processingStage: 'upload_received',
                  processingMessage: 'Uploading PDF bytes to backend...',
                }
              : doc,
          ),
        );

        try {
          const result = await processDocumentWithProgress(item.file, {
            onUploadProgress: (pct) => {
              lastProgressPct = pct;
              onItemUpdate?.(item.localId, {
                status: 'uploading',
                uploadProgressPct: pct,
                errorMessage: null,
              });
              setManagedDocs((prev) =>
                prev.map((doc) =>
                  doc.id === item.localId
                    ? { ...doc, uploadProgressPct: pct }
                    : doc,
                ),
              );
            },
            onUploadTransferComplete: () => {
              lastProgressPct = 100;
              onItemUpdate?.(item.localId, {
                status: 'processing',
                uploadProgressPct: 100,
                errorMessage: null,
              });
              setManagedDocs((prev) =>
                prev.map((doc) =>
                  doc.id === item.localId
                    ? {
                        ...doc,
                        status: 'processing',
                        uploadProgressPct: 100,
                        processingStage: 'text_extraction',
                        processingMessage:
                          'Upload received. Running PyMuPDF page text extraction...',
                      }
                    : doc,
                ),
              );
            },
          });

          succeeded += 1;
          setProcessedDocs((prev) => [result, ...prev]);
          setSelectedDocIndex(0);
          setSelectedManagedDocId(item.localId);

          onItemUpdate?.(item.localId, {
            status: 'completed',
            uploadProgressPct: 100,
            errorMessage: null,
          });

          setManagedDocs((prev) =>
            prev.map((doc) =>
              doc.id === item.localId
                ? {
                    ...doc,
                    documentName: result.document_name,
                    fileSizeBytes: result.file_size_bytes,
                    pageCount: result.page_count,
                    totalCharacters: result.total_characters,
                    processedAt: result.processed_at,
                    status: 'completed',
                    uploadProgressPct: 100,
                    processingStage: 'processing_completed',
                    processingMessage: `Extracted ${result.page_count} page(s) via PyMuPDF.`,
                    errorMessage: null,
                    pages: result.pages,
                  }
                : doc,
            ),
          );
        } catch (err) {
          failed += 1;
          const message =
            err instanceof Error
              ? err.message
              : 'Upload or extraction failed on backend.';
          onItemUpdate?.(item.localId, {
            status: 'failed',
            uploadProgressPct: lastProgressPct,
            errorMessage: message,
          });
          setManagedDocs((prev) =>
            prev.map((doc) =>
              doc.id === item.localId
                ? {
                    ...doc,
                    status: 'failed',
                    processingStage: 'processing_failed',
                    processingMessage: message,
                    errorMessage: message,
                  }
                : doc,
            ),
          );
        }
      }

      setNotifications((prev) => [
        {
          id: `${Date.now()}-batch`,
          tone: failed > 0 && succeeded === 0 ? 'error' : failed > 0 ? 'warning' : 'success',
          title: 'Document Intake Batch Complete',
          message: `Processed ${succeeded} document(s) successfully${failed > 0 ? `, ${failed} failed` : ''}.`,
        },
        ...prev.slice(0, 2),
      ]);

      uploadLockRef.current = false;
      setIsUploading(false);
    },
    [],
  );

  const removeManagedDoc = useCallback((docId: string) => {
    setManagedDocs((prev) => prev.filter((doc) => doc.id !== docId));
    setSelectedManagedDocId((current) => (current === docId ? null : current));
  }, []);

  return (
    <DprSessionContext.Provider
      value={{
        health: healthQuery.data ?? null,
        backendOnline,
        healthError,
        isCheckingHealth: healthQuery.isFetching,
        recheckHealth,
        activeProjectId,
        setActiveProjectId,
        processedDocs,
        managedDocs,
        selectedDocIndex,
        setSelectedDocIndex,
        selectedManagedDocId,
        setSelectedManagedDocId,
        isUploading,
        uploadError,
        uploadPdf,
        uploadDocumentsBatch,
        removeManagedDoc,
        notifications,
        dismissNotification,
      }}
    >
      {children}
    </DprSessionContext.Provider>
  );
}

export function useDprSession(): DprSessionContextValue {
  const ctx = useContext(DprSessionContext);
  if (!ctx) {
    throw new Error('useDprSession must be used within DprSessionProvider');
  }
  return ctx;
}
