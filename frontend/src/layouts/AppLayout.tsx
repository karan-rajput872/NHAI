import { useEffect, useState } from 'react';
import { Outlet, useParams } from 'react-router-dom';
import { MainContent } from '../components/layout/MainContent';
import { Topbar } from '../components/layout/Topbar';
import { Sidebar } from '../components/Sidebar';
import { ErrorState, LoadingState } from '../components/ui';
import { DEMO_GUEST_MODE } from '../config/demoMode';
import { useDprSession } from '../context/DprSessionContext';

export function AppLayout() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const {
    backendOnline,
    currentUser,
    isAuthLoading,
    authError,
    healthError,
    recheckHealth,
    retryGuestSession,
    setActiveProjectId,
  } = useDprSession();
  const { id } = useParams<{ id?: string }>();

  useEffect(() => {
    if (id && id !== 'new') {
      setActiveProjectId(id);
    }
  }, [id, setActiveProjectId]);

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <Sidebar
        backendOnline={backendOnline}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onOpenMobileMenu={() => setMobileNavOpen(true)} />
        <MainContent>
          {DEMO_GUEST_MODE && !currentUser ? (
            isAuthLoading || backendOnline === null ? (
              <LoadingState label="Initializing isolated guest demo workspace..." />
            ) : (
              <ErrorState
                title="Demo Workspace Unavailable"
                message={
                  authError ||
                  healthError ||
                  'Unable to reach the backend API to initialize a guest workspace session.'
                }
                onRetry={() => {
                  void recheckHealth().then(() => retryGuestSession());
                }}
              />
            )
          ) : (
            <Outlet />
          )}
        </MainContent>
      </div>
    </div>
  );
}
