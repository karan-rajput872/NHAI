import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ApiHttpError,
  classifyApiHealthState,
  fetchHealth,
  getAuthToken,
  getRefreshToken,
  processDocument,
  subscribeToUnauthorized,
  type ApiHealthState,
} from '../services/api';
import { DEMO_GUEST_MODE } from '../config/demoMode';
import {
  createGuestSession,
  fetchCurrentUser,
  logout as clearAuthSession,
  type AuthUser,
} from '../services/authService';
import { uploadDocumentWithProgress } from '../services/documentService';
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

export type AuthLifecycleState =
  | 'INITIALIZING'
  | 'AUTHENTICATED'
  | 'GUEST'
  | 'UNAUTHENTICATED'
  | 'SESSION_EXPIRED'
  | 'AUTH_ERROR';

interface DprSessionContextValue {
  health: HealthStatus | null;
  backendOnline: boolean | null;
  apiStatusState: ApiHealthState;
  healthError: string | null;
  isCheckingHealth: boolean;
  recheckHealth: () => Promise<void>;
  currentUser: AuthUser | null;
  authState: AuthLifecycleState;
  isRegisteredUser: boolean;
  isAuthenticated: boolean;
  isAuthLoading: boolean;
  authError: string | null;
  retryGuestSession: () => void;
  clearAuthError: () => void;
  refreshCurrentUser: () => Promise<void>;
  startGuestSession: () => Promise<boolean>;
  signOut: () => void;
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
  const queryClient = useQueryClient();
  const [activeProjectId, setActiveProjectId] = useState('default');
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [isAuthLoading, setIsAuthLoading] = useState<boolean>(() =>
    Boolean(getAuthToken() || getRefreshToken()),
  );
  const [authError, setAuthError] = useState<string | null>(null);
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
  const guestInitRef = useRef(false);
  const explicitSignOutRef = useRef(false);
  const sessionInvalidatedRef = useRef(false);
  const previousUserIdRef = useRef<string | null>(null);

  const healthQuery = useQuery({
    queryKey: ['backend-health'],
    queryFn: ({ signal }) => fetchHealth(signal),
    retry: 1,
    refetchOnWindowFocus: false,
  });

  const apiStatusState = classifyApiHealthState(
    healthQuery.isLoading,
    healthQuery.data,
    healthQuery.isError ? healthQuery.error : null,
  );

  const backendOnline =
    apiStatusState === 'checking'
      ? null
      : apiStatusState === 'healthy' || apiStatusState === 'unauthorized';

  const healthError = healthQuery.isError
    ? healthQuery.error instanceof Error
      ? healthQuery.error.message
      : 'Unable to reach backend API.'
    : null;

  const recheckHealth = useCallback(async () => {
    await healthQuery.refetch();
  }, [healthQuery]);

  const clearAuthError = useCallback(() => {
    setAuthError(null);
  }, []);

  const clearUserWorkspaceState = useCallback(() => {
    setActiveProjectId('default');
    setProcessedDocs([]);
    setManagedDocs([]);
    setSelectedDocIndex(0);
    setSelectedManagedDocId(null);
    setUploadError(null);
    queryClient.clear();
  }, [queryClient]);

  const refreshCurrentUser = useCallback(async () => {
    if (!getAuthToken() && !getRefreshToken()) {
      setCurrentUser(null);
      setIsAuthLoading(false);
      return;
    }
    setIsAuthLoading(true);
    try {
      const user = await fetchCurrentUser();
      if (user && previousUserIdRef.current && previousUserIdRef.current !== user.id) {
        clearUserWorkspaceState();
      }
      previousUserIdRef.current = user?.id ?? null;
      explicitSignOutRef.current = false;
      sessionInvalidatedRef.current = false;
      setAuthError(null);
      setCurrentUser(user);
    } catch {
      clearAuthSession();
      previousUserIdRef.current = null;
      sessionInvalidatedRef.current = true;
      setCurrentUser(null);
      setAuthError(
        DEMO_GUEST_MODE
          ? 'Your demo workspace session expired or could not be verified. Click Retry to initialize a fresh guest session.'
          : 'Your session has expired or could not be verified. Please sign in to continue.',
      );
    } finally {
      setIsAuthLoading(false);
    }
  }, [clearUserWorkspaceState]);

  const startGuestSession = useCallback(async (): Promise<boolean> => {
    setIsAuthLoading(true);
    setAuthError(null);
    explicitSignOutRef.current = false;
    sessionInvalidatedRef.current = false;
    guestInitRef.current = true;
    try {
      const res = await createGuestSession();
      if (previousUserIdRef.current && previousUserIdRef.current !== res.user.id) {
        clearUserWorkspaceState();
      }
      previousUserIdRef.current = res.user.id;
      setCurrentUser(res.user);
      return true;
    } catch (err) {
      setCurrentUser(null);
      const message =
        err instanceof Error && err.message.trim()
          ? err.message
          : 'Unable to initialize guest workspace. Please sign in to continue.';
      setAuthError(message);
      return false;
    } finally {
      setIsAuthLoading(false);
    }
  }, [clearUserWorkspaceState]);

  const signOut = useCallback(() => {
    explicitSignOutRef.current = true;
    sessionInvalidatedRef.current = false;
    guestInitRef.current = false;
    previousUserIdRef.current = null;
    void clearAuthSession();
    setCurrentUser(null);
    setAuthError(null);
    clearUserWorkspaceState();
  }, [clearUserWorkspaceState]);

  useEffect(() => {
    return subscribeToUnauthorized(() => {
      sessionInvalidatedRef.current = true;
      previousUserIdRef.current = null;
      setCurrentUser(null);
      clearUserWorkspaceState();
      setAuthError(
        DEMO_GUEST_MODE
          ? 'Your demo workspace session expired or is invalid. Click Retry to start a fresh guest session.'
          : 'Your session has expired or is invalid. Please sign in to continue.',
      );
      setNotifications((prev) => [
        {
          id: `${Date.now()}-auth-expired`,
          tone: 'error',
          title: 'Authentication Required',
          message: DEMO_GUEST_MODE
            ? 'Your guest session expired or was rejected (HTTP 401). Click Retry in the workspace banner to re-initialize.'
            : 'Your session expired or was rejected (HTTP 401). Sign in again to upload or access DPR documents.',
        },
        ...prev.slice(0, 2),
      ]);
    });
  }, [clearUserWorkspaceState]);

  useEffect(() => {
    void refreshCurrentUser();
  }, [refreshCurrentUser]);

  useEffect(() => {
    if (
      backendOnline !== true ||
      isAuthLoading ||
      currentUser !== null ||
      getAuthToken() !== null ||
      getRefreshToken() !== null ||
      guestInitRef.current ||
      explicitSignOutRef.current ||
      sessionInvalidatedRef.current
    ) {
      return;
    }

    guestInitRef.current = true;
    setIsAuthLoading(true);
    void createGuestSession()
      .then((res) => {
        previousUserIdRef.current = res.user.id;
        setAuthError(null);
        setCurrentUser(res.user);
      })
      .catch((err) => {
        setCurrentUser(null);
        const message =
          err instanceof Error && err.message.trim()
            ? err.message
            : 'Unable to initialize guest workspace.';
        setAuthError(message);
      })
      .finally(() => {
        setIsAuthLoading(false);
      });
  }, [backendOnline, isAuthLoading, currentUser]);

  const retryGuestSession = useCallback(() => {
    if (isAuthLoading) return;
    clearAuthSession();
    guestInitRef.current = false;
    explicitSignOutRef.current = false;
    sessionInvalidatedRef.current = false;
    void startGuestSession();
  }, [isAuthLoading, startGuestSession]);

  const dismissNotification = useCallback((id: string) => {
    setNotifications((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const uploadPdf = useCallback(async (file: File) => {
    if (uploadLockRef.current) return;
    if (!getAuthToken() || !currentUser) {
      const msg =
        'Authentication required. Please sign in before uploading DPR PDFs.';
      setUploadError(msg);
      setAuthError((prev) => prev ?? msg);
      return;
    }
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
  }, [activeProjectId, currentUser]);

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

      if (!getAuthToken() || !currentUser) {
        const authMsg =
          'Authentication credentials were not provided. Please sign in to upload DPR documents.';
        setUploadError(authMsg);
        setAuthError((prev) => prev ?? authMsg);
        for (const item of items) {
          onItemUpdate?.(item.localId, {
            status: 'failed',
            uploadProgressPct: 0,
            errorMessage: authMsg,
          });
        }
        setNotifications((prev) => [
          {
            id: `${Date.now()}-auth-missing`,
            tone: 'error',
            title: 'Sign In Required',
            message: authMsg,
          },
          ...prev.slice(0, 2),
        ]);
        return;
      }

      uploadLockRef.current = true;
      setIsUploading(true);
      setUploadError(null);

      const itemIds = new Set(items.map((item) => item.localId));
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

      setManagedDocs((prev) => [
        ...initialRecords,
        ...prev.filter((doc) => !itemIds.has(doc.id)),
      ]);

      let succeeded = 0;
      let failed = 0;
      let stoppedForAuth = false;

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
          const result = await uploadDocumentWithProgress(
            item.file,
            item.category,
            projectId,
            {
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
                            'Upload received. Running PyMuPDF extraction & persistence...',
                        }
                      : doc,
                  ),
                );
              },
            },
          );

          succeeded += 1;
          setSelectedManagedDocId(result.id);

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
                    id: result.id,
                    projectId: result.project_id ?? projectId,
                    documentName: result.original_filename,
                    fileSizeBytes: result.file_size_bytes,
                    pageCount: result.page_count,
                    totalCharacters: result.total_characters,
                    processedAt: result.processed_at || result.uploaded_at,
                    status: 'completed',
                    uploadProgressPct: 100,
                    processingStage: 'processing_completed',
                    processingMessage: `Stored & extracted ${result.page_count} page(s).`,
                    errorMessage: null,
                    source: 'project_async_api',
                  }
                : doc,
            ),
          );
        } catch (err) {
          failed += 1;
          const isUnauthorized =
            err instanceof ApiHttpError && err.statusCode === 401;
          const message = isUnauthorized
            ? 'Session expired or unauthorized (HTTP 401). Please sign in again and retry.'
            : err instanceof Error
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
          if (isUnauthorized) {
            stoppedForAuth = true;
            setUploadError(message);
            break;
          }
        }
      }

      if (succeeded > 0) {
        void queryClient.invalidateQueries({
          queryKey: ['project-documents', projectId],
        });
        void queryClient.invalidateQueries({ queryKey: ['projects'] });
      }

      if (!stoppedForAuth) {
        setNotifications((prev) => [
          {
            id: `${Date.now()}-batch`,
            tone: failed > 0 && succeeded === 0 ? 'error' : failed > 0 ? 'warning' : 'success',
            title: 'Document Intake Batch Complete',
            message: `Processed ${succeeded} document(s) successfully${failed > 0 ? `, ${failed} failed` : ''}.`,
          },
          ...prev.slice(0, 2),
        ]);
      }

      uploadLockRef.current = false;
      setIsUploading(false);
    },
    [currentUser, queryClient],
  );

  const removeManagedDoc = useCallback((docId: string) => {
    setManagedDocs((prev) => prev.filter((doc) => doc.id !== docId));
    setSelectedManagedDocId((current) => (current === docId ? null : current));
  }, []);

  const isRegisteredUser = Boolean(
    currentUser && !currentUser.is_guest && currentUser.auth_provider !== 'guest',
  );

  const authState: AuthLifecycleState = isAuthLoading
    ? 'INITIALIZING'
    : currentUser
      ? isRegisteredUser
        ? 'AUTHENTICATED'
        : 'GUEST'
      : sessionInvalidatedRef.current
        ? 'SESSION_EXPIRED'
        : authError
          ? 'AUTH_ERROR'
          : 'UNAUTHENTICATED';

  return (
    <DprSessionContext.Provider
      value={{
        health: healthQuery.data ?? null,
        backendOnline,
        apiStatusState,
        healthError,
        isCheckingHealth: healthQuery.isFetching,
        recheckHealth,
        currentUser,
        authState,
        isRegisteredUser,
        isAuthenticated: Boolean(currentUser && getAuthToken()),
        isAuthLoading,
        authError,
        retryGuestSession,
        clearAuthError,
        refreshCurrentUser,
        startGuestSession,
        signOut,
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
