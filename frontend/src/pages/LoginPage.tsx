import { FormEvent, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ShieldCheck } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { useDprSession } from '../context/DprSessionContext';
import { loginWithCredentials } from '../services/authService';

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { refreshCurrentUser, startGuestSession, authError, clearAuthError, isAuthLoading } =
    useDprSession();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const rawFrom = (location.state as { from?: string } | null)?.from;
  const redirectTarget =
    typeof rawFrom === 'string' && rawFrom.startsWith('/') && rawFrom !== '/login'
      ? rawFrom
      : '/dashboard';

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    clearAuthError();
    setSubmitting(true);
    try {
      await loginWithCredentials(email.trim(), password);
      await refreshCurrentUser();
      navigate(redirectTarget, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in.');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleGuestContinue() {
    setError(null);
    clearAuthError();
    const ok = await startGuestSession();
    if (ok) {
      navigate(redirectTarget, { replace: true });
    }
  }

  const displayError = error || authError;

  return (
    <div className="mx-auto mt-10 max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-5 flex items-center gap-2.5">
        <ShieldCheck className="h-6 w-6 text-slate-800" aria-hidden="true" />
        <div>
          <h1 className="text-lg font-semibold text-slate-900">
            Sign in to DPR SENTRY
          </h1>
          <p className="text-xs text-slate-500">
            Role-based engineering access (Bearer JWT session)
          </p>
        </div>
      </div>

      {displayError && (
        <div
          role="alert"
          className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {displayError}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label
            htmlFor="login-email"
            className="mb-1 block text-xs font-medium text-slate-700"
          >
            Email address
          </label>
          <input
            id="login-email"
            type="email"
            required
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-600 focus:outline-none focus:ring-1 focus:ring-slate-600"
            placeholder="engineer@nhai.gov.in"
          />
        </div>

        <div>
          <label
            htmlFor="login-password"
            className="mb-1 block text-xs font-medium text-slate-700"
          >
            Password
          </label>
          <input
            id="login-password"
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-600 focus:outline-none focus:ring-1 focus:ring-slate-600"
          />
        </div>

        <Button
          type="submit"
          disabled={submitting || isAuthLoading}
          className="w-full"
        >
          {submitting ? 'Signing in...' : 'Sign in'}
        </Button>
      </form>

      <div className="mt-5 border-t border-slate-200 pt-4">
        <p className="mb-2 text-xs text-slate-500">
          Need an isolated sandbox without persistent credentials?
        </p>
        <Button
          type="button"
          variant="secondary"
          disabled={submitting || isAuthLoading}
          onClick={() => void handleGuestContinue()}
          className="w-full"
        >
          {isAuthLoading ? 'Initializing...' : 'Continue with Isolated Guest Workspace'}
        </Button>
      </div>
    </div>
  );
}
