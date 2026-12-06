import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { KeyRound, LogOut, Shield, Trash2, User } from 'lucide-react';
import { PageHeader } from '../components/PageHeader';
import { GoogleSignInButton } from '../components/auth/GoogleSignInButton';
import { Button, EmptyState, LoadingState, StatusBadge } from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';
import {
  changeMyPassword,
  linkGoogleAccount,
  listActiveSessions,
  logoutAllSessions,
  resendVerificationEmail,
  revokeActiveSession,
  unlinkGoogleAccount,
  updateMyProfile,
  type SessionItem,
} from '../services/authService';

export function AccountSettingsPage() {
  const {
    currentUser,
    isRegisteredUser,
    isAuthLoading,
    refreshCurrentUser,
    signOut,
  } = useDprSession();

  const [fullName, setFullName] = useState(currentUser?.full_name ?? '');
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setFullName(currentUser?.full_name ?? '');
  }, [currentUser?.full_name]);

  const loadSessions = useCallback(async () => {
    if (!isRegisteredUser) return;
    try {
      const res = await listActiveSessions();
      setSessions(res.items);
    } catch {
      setSessions([]);
    }
  }, [isRegisteredUser]);

  useEffect(() => {
    void loadSessions();
  }, [loadSessions]);

  if (isAuthLoading) {
    return <LoadingState label="Loading account settings..." />;
  }

  if (!isRegisteredUser || !currentUser) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Account Settings"
          description="Manage your registered profile, password, Google sign-in link, and persistent sessions."
        />
        <EmptyState
          icon={<User className="h-5 w-5" />}
          title="You are currently in a Guest Workspace"
          description="Sign in or create a registered account to save profile details, link Google Sign-In, and manage persistent sessions."
          action={
            <div className="flex flex-wrap gap-2">
              <Link to="/login">
                <Button variant="primary" size="sm">Sign In</Button>
              </Link>
              <Link to="/register">
                <Button variant="secondary" size="sm">Create Account</Button>
              </Link>
            </div>
          }
        />
      </div>
    );
  }

  async function handleProfileSave(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setStatusMessage(null);
    setErrorMessage(null);
    try {
      await updateMyProfile(fullName.trim());
      await refreshCurrentUser();
      setStatusMessage('Profile updated.');
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Profile update failed.');
    } finally {
      setBusy(false);
    }
  }

  async function handlePasswordSave(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setStatusMessage(null);
    setErrorMessage(null);
    try {
      const res = await changeMyPassword({
        current_password: currentUser?.has_password ? currentPassword : undefined,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setStatusMessage(res.message);
      await refreshCurrentUser();
      await loadSessions();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Password change failed.');
    } finally {
      setBusy(false);
    }
  }

  async function handleRevokeSession(id: string) {
    setBusy(true);
    try {
      await revokeActiveSession(id);
      await loadSessions();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Failed to revoke session.');
    } finally {
      setBusy(false);
    }
  }

  async function handleLogoutAll() {
    setBusy(true);
    try {
      await logoutAllSessions();
      signOut();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Failed to revoke all sessions.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Account Settings"
        description="Manage your registered DPR SENTRY identity, security credentials, and active sessions."
        actions={
          <Button variant="secondary" size="sm" leftIcon={<LogOut className="h-3.5 w-3.5" />} onClick={signOut}>
            Sign Out
          </Button>
        }
      />

      {errorMessage && (
        <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700">
          {errorMessage}
        </div>
      )}
      {statusMessage && (
        <div role="status" className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
          {statusMessage}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-lg border border-slate-200 bg-white p-5">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
            <User className="h-4 w-4 text-blue-600" /> Profile Information
          </h2>
          <form onSubmit={handleProfileSave} className="space-y-3">
            <div>
              <label htmlFor="profile-name" className="mb-1 block text-xs font-medium text-slate-700">
                Full name
              </label>
              <input
                id="profile-name"
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <p className="text-slate-500">Email</p>
                <p className="font-medium text-slate-900">{currentUser.email}</p>
              </div>
              <div>
                <p className="text-slate-500">Verification</p>
                <div className="mt-0.5 flex items-center gap-2">
                  <StatusBadge
                    tone={currentUser.email_verified ? 'live' : 'warning'}
                    label={currentUser.email_verified ? 'Verified' : 'Unverified'}
                  />
                  {!currentUser.email_verified && (
                    <button
                      type="button"
                      onClick={() =>
                        void resendVerificationEmail()
                          .then((r) => setStatusMessage(r.message))
                          .catch((e) => setErrorMessage(e instanceof Error ? e.message : 'Failed'))
                      }
                      className="text-blue-600 hover:underline"
                    >
                      Resend
                    </button>
                  )}
                </div>
              </div>
            </div>
            <Button type="submit" variant="primary" size="sm" loading={busy}>
              Save Profile
            </Button>
          </form>
        </section>

        <section className="rounded-lg border border-slate-200 bg-white p-5">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
            <KeyRound className="h-4 w-4 text-blue-600" /> Password & Google Sign-In
          </h2>
          <form onSubmit={handlePasswordSave} className="space-y-3">
            {currentUser.has_password && (
              <div>
                <label htmlFor="cur-pw" className="mb-1 block text-xs font-medium text-slate-700">
                  Current password
                </label>
                <input
                  id="cur-pw"
                  type="password"
                  required
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            )}
            <div>
              <label htmlFor="new-pw" className="mb-1 block text-xs font-medium text-slate-700">
                New password
              </label>
              <input
                id="new-pw"
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="conf-pw" className="mb-1 block text-xs font-medium text-slate-700">
                Confirm new password
              </label>
              <input
                id="conf-pw"
                type="password"
                required
                minLength={8}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <Button type="submit" variant="primary" size="sm" loading={busy}>
              {currentUser.has_password ? 'Update Password' : 'Set Account Password'}
            </Button>
          </form>

          <div className="mt-4 border-t border-slate-200 pt-4">
            <p className="mb-2 text-xs font-medium text-slate-700">Link / Unlink Google Account</p>
            <div className="space-y-2">
              <GoogleSignInButton
                text="continue_with"
                disabled={busy}
                onCredential={async (idToken) => {
                  const r = await linkGoogleAccount(idToken);
                  setStatusMessage(r.message);
                }}
                onError={(msg) => setErrorMessage(msg)}
              />
              {currentUser.has_password && (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    void unlinkGoogleAccount()
                      .then((r) => setStatusMessage(r.message))
                      .catch((e) => setErrorMessage(e instanceof Error ? e.message : 'Unlink failed'))
                  }
                >
                  Unlink Google Account
                </Button>
              )}
            </div>
          </div>
        </section>
      </div>

      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Shield className="h-4 w-4 text-blue-600" /> Active Persistent Sessions ({sessions.length})
          </h2>
          <Button variant="secondary" size="sm" onClick={() => void handleLogoutAll()}>
            Sign Out All Devices
          </Button>
        </div>
        {sessions.length === 0 ? (
          <p className="text-xs text-slate-500">No active persistent refresh sessions.</p>
        ) : (
          <div className="divide-y divide-slate-100 text-xs">
            {sessions.map((s) => (
              <div key={s.id} className="flex items-center justify-between py-2.5">
                <div>
                  <p className="font-medium text-slate-900">
                    {s.remember_me ? 'Remembered Session' : 'Standard Session'}
                  </p>
                  <p className="text-slate-500">
                    {s.user_agent || 'Browser session'} &middot; Expires {new Date(s.expires_at).toLocaleDateString()}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => void handleRevokeSession(s.id)}
                  aria-label="Revoke session"
                  className="rounded p-1.5 text-slate-500 hover:bg-red-50 hover:text-red-700"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
